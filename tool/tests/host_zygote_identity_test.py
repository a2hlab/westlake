#!/usr/bin/env python3
# host-suite: darwin-safe
"""Exercise the bootstrap against host property files. Set AOSP_ROOT for source cross-checks."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
BOOTSTRAP_PATH = ROOT / "src/framework/zygote-x/src/oh_zygote_bootstrap.cpp"
BOOTSTRAP = BOOTSTRAP_PATH.read_text()
# Verify zygote.cfg and oh_zygote_bootstrap.cpp bridge the single D2 master switch (default OFF).
ZYGOTE_CFG_SRC = ROOT / "src/framework/zygote-x/config/zygote.cfg"
ZYGOTE_CFG_OUT = ROOT / "out/config/zygote-x/config/zygote.cfg"
CONFIG = (ROOT / "src/framework/assets/etc/build.prop").read_text()
FIXTURE = Path(__file__).with_name("host_zygote_identity_fixture.cpp")
PATCHES = ROOT / "src/aosp_patches"
APP_PATH = Path("frameworks/base/core/java/android/app")
OH_PATCHES = ROOT / "src/ohos_patches/foundation"
OH_D2_SERVICES = (
    OH_PATCHES / "ability/ability_runtime/services/appmgr/src/app_mgr_service_inner.cpp.patch",
    OH_PATCHES / "bundlemanager/bundle_framework/services/bundlemgr/src/bundle_mgr_host_impl.gms-d2.cpp.patch",
)
BOOT_DEFAULTS = dict(zip(("ro.bootloader", "ro.baseband", "ro.bootmode", "ro.revision"),
                         ("unknown", "unknown", "unknown", "0")))
CONSTANTS = {"ro.actionable_compatible_property.enabled": "true",
             "ro.postinstall.fstab.prefix": "/system", "ro.force.debuggable": "0"}


def prop_text(values):
    return "".join(f"{k}={v}\n" for k, v in values.items())


def props(output):
    return dict(line.split("=", 1) for line in output.splitlines() if line and not line.startswith("#"))


def apply_preferences_patches(work):
    aosp_base = Path(os.environ["AOSP_ROOT"]) / "frameworks/base"
    (work / APP_PATH).mkdir(parents=True)
    for filename in ("ContextImpl.java", "SharedPreferencesImpl.java"):
        source = "core/java/android/app/" + filename
        # Use pristine bytes even when the host AOSP worktree has local patches.
        (work / APP_PATH / filename).write_bytes(subprocess.check_output(
            ["git", "-C", str(aosp_base), "show", "HEAD:" + source],
        ))
    subprocess.run(["git", "init", "-q"], cwd=work, check=True)
    for patch in ("ContextImpl.java.patch", "ContextImpl.gms-d2-preferences.java.patch",
                  "SharedPreferencesImpl.java.patch"):
        subprocess.run(["git", "apply", str(PATCHES / APP_PATH / patch)], cwd=work, check=True)


def compile_bootstrap_binary(build):
    build.mkdir(parents=True, exist_ok=True)
    # Compile the production functions and their call order with host I/O and Bionic fixtures.
    section = BOOTSTRAP.split("bool readTrimmed(", 1)[1].split("}  // namespace", 1)[0]
    (build / "bootstrap_seed.inc").write_text("bool readTrimmed(" + section)
    startup = BOOTSTRAP.split("bool bootstrapProperties() {", 1)[1]
    publish = startup.split("bool allSeeded = true;", 1)[1].split("/*", 1)[0]
    (build / "bootstrap_publish.inc").write_text("bool allSeeded = true;" + publish)
    binary = build / "seed"
    subprocess.run([os.environ.get("CXX", "c++"), "-std=c++17", "-Wall", "-Werror", "-I", str(build),
                    str(FIXTURE), "-o", str(binary)], check=True)
    return binary


def build_ravenwood_context_harness(work, context, preferences, gate_override=None):
    """Compile real AOSP SystemProperties.java + real RavenwoodSystemProperties.java
    (loading AOSP's real ravenwood-build.prop) + JNI bridge mirroring ravenwood_sysprop.cpp
    and RavenwoodRunnerState.checkSystemPropertyAccessInner(), together with patched
    ContextImpl / SharedPreferencesImpl methods."""
    aosp_root = Path(os.environ["AOSP_ROOT"])
    aosp_base = aosp_root / "frameworks/base"
    java_home = os.environ.get("JAVA_HOME")
    javac = str(Path(java_home) / "bin/javac") if java_home else shutil.which("javac")
    assert javac is not None, "JDK required for the Ravenwood preferences test"
    jdk_root = Path(javac).resolve().parents[1]
    java = str(Path(javac).with_name("java"))

    gate_match = re.search(r"^    static boolean d2StorageEnabled\(\) \{\n.*?^    \}", context, re.M | re.S)
    assert gate_match is not None
    gate_src = gate_override if gate_override is not None else gate_match[0]
    get_app_info = re.search(r"^    public ApplicationInfo getApplicationInfo\(\) \{\n.*?^    \}", context, re.M | re.S)
    assert get_app_info is not None
    check_path = re.search(r"^    private void checkD2StoragePath\(File path\) \{\n.*?^    \}", context, re.M | re.S)
    assert check_path is not None
    lookup = re.search(r"^    public SharedPreferences getSharedPreferences\(File file, int mode\) \{"
                       r".*?^    \}", context, re.S | re.M)
    assert lookup is not None
    constructors = re.findall(r"^    SharedPreferencesImpl\(File file, int mode.*?^    \}",
                              preferences, re.S | re.M)
    assert len(constructors) == 2

    # 1. Real unmodified AOSP SystemProperties.java + real unmodified RavenwoodSystemProperties.java.
    src_dir = work / "src"
    sysprops_dst = src_dir / "android/os/SystemProperties.java"
    sysprops_dst.parent.mkdir(parents=True, exist_ok=True)
    sysprops_dst.write_bytes(subprocess.check_output(
        ["git", "-C", str(aosp_base), "show", "HEAD:core/java/android/os/SystemProperties.java"],
    ))
    rv_props_dst = src_dir / "android/platform/test/ravenwood/RavenwoodSystemProperties.java"
    rv_props_dst.parent.mkdir(parents=True, exist_ok=True)
    rv_props_dst.write_bytes(subprocess.check_output(
        ["git", "-C", str(aosp_base), "show",
         "HEAD:ravenwood/junit-impl-src/android/platform/test/ravenwood/RavenwoodSystemProperties.java"],
    ))

    # 2. Real AOSP ravenwood-build.prop + device build.prop satisfying $$$<deviceKey> references.
    rv_runtime = work / "rv_runtime"
    rv_data = rv_runtime / "ravenwood-data"
    rv_data.mkdir(parents=True, exist_ok=True)
    rv_prop_bytes = subprocess.check_output(
        ["git", "-C", str(aosp_base), "show", "HEAD:ravenwood/texts/ravenwood-build.prop"],
    )
    (rv_data / "ravenwood-build.prop").write_bytes(rv_prop_bytes)
    dev_keys = []
    for line in rv_prop_bytes.decode("utf-8").splitlines():
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        _, val = s.split("=", 1)
        val = val.strip()
        if val.startswith("$$$") and val[3:] not in ("r", "w"):
            dev_keys.append(val[3:])
    (rv_data / "build.prop").write_text("".join(f"{k}=test\n" for k in sorted(set(dev_keys))))

    # 3. Minimal compile-time annotations & Ravenwood runtime glue (never replacing SystemProperties!).
    stubs = {
        "android/annotation/NonNull.java": "package android.annotation;\npublic @interface NonNull {}\n",
        "android/annotation/Nullable.java": "package android.annotation;\npublic @interface Nullable {}\n",
        "android/annotation/SystemApi.java": "package android.annotation;\npublic @interface SystemApi {}\n",
        "android/compat/annotation/UnsupportedAppUsage.java": (
            "package android.compat.annotation;\n"
            "public @interface UnsupportedAppUsage { int maxTargetSdk() default 0; long trackingBug() default 0; }\n"
        ),
        "android/ravenwood/annotation/RavenwoodKeepWholeClass.java": (
            "package android.ravenwood.annotation;\npublic @interface RavenwoodKeepWholeClass {}\n"
        ),
        "com/android/internal/annotations/GuardedBy.java": (
            "package com.android.internal.annotations;\npublic @interface GuardedBy { String[] value(); }\n"
        ),
        "dalvik/annotation/optimization/CriticalNative.java": (
            "package dalvik.annotation.optimization;\npublic @interface CriticalNative {}\n"
        ),
        "dalvik/annotation/optimization/FastNative.java": (
            "package dalvik.annotation.optimization;\npublic @interface FastNative {}\n"
        ),
        "android/os/Build.java": (
            "package android.os;\n"
            "public final class Build { public static final class VERSION_CODES { public static final int P = 28; public static final int R = 30; } }\n"
        ),
        "android/os/Binder.java": (
            "package android.os;\n"
            "public class Binder {\n"
            "    public static long clearCallingIdentity() { return 0L; }\n"
            "    public static void restoreCallingIdentity(long token) {}\n"
            "}\n"
        ),
        "android/util/Log.java": (
            "package android.util;\n"
            "public final class Log {\n"
            "    public static int d(String t, String m, Throwable tr) { return 0; }\n"
            "    public static int i(String t, String m) { return 0; }\n"
            "    public static int v(String t, String m) { return 0; }\n"
            "    public static int w(String t, String m) { return 0; }\n"
            "    public static int w(String t, String m, Throwable tr) { return 0; }\n"
            "    public static int e(String t, String m, Throwable tr) { return 0; }\n"
            "}\n"
        ),
        "android/util/MutableInt.java": (
            "package android.util;\npublic final class MutableInt { public int value; public MutableInt(int v) { value = v; } }\n"
        ),
        "libcore/util/HexEncoding.java": (
            "package libcore.util;\n"
            "public final class HexEncoding {\n"
            "    public static String encodeToString(byte[] b) { return \"\"; }\n"
            "    public static String encodeToString(byte[] b, boolean u) { return \"\"; }\n"
            "}\n"
        ),
        "com/android/ravenwood/common/RavenwoodInternalUtils.java": (
            "package com.android.ravenwood.common;\n"
            "public final class RavenwoodInternalUtils {\n"
            "    public static final String TAG = \"Ravenwood\";\n"
            "    public static final boolean RAVENWOOD_VERBOSE_LOGGING = false;\n"
            "    public static String getRavenwoodRuntimePath() { return System.getProperty(\"test.ravenwood.runtime\") + \"/\"; }\n"
            "}\n"
        ),
        "com/android/ravenwood/RavenwoodRuntimeNative.java": (
            "package com.android.ravenwood;\n"
            "import java.util.concurrent.ConcurrentHashMap;\n"
            "public final class RavenwoodRuntimeNative {\n"
            "    public static final ConcurrentHashMap<String, String> PROPS = new ConcurrentHashMap<>();\n"
            "    public static void setSystemProperty(String k, String v) { PROPS.put(k, v); }\n"
            "    public static void removeSystemProperty(String k) { PROPS.remove(k); }\n"
            "}\n"
        ),
        "android/platform/test/ravenwood/RavenwoodEnvironment.java": (
            "package android.platform.test.ravenwood;\n"
            "public final class RavenwoodEnvironment {\n"
            "    private static final RavenwoodEnvironment INST = new RavenwoodEnvironment();\n"
            "    public static RavenwoodEnvironment getInstance() { return INST; }\n"
            "    public String perTestSyspropFile() { return System.getProperty(\"test.ravenwood.pertest\", \"/nonexistent-pertest\"); }\n"
            "    public String[] getArrayEnvVar(String name) { return new String[0]; }\n"
            "}\n"
        ),
        "android/platform/test/ravenwood/RavenwoodStrictBridge.java": (
            "package android.platform.test.ravenwood;\n"
            "import com.android.ravenwood.RavenwoodRuntimeNative;\n"
            "public final class RavenwoodStrictBridge {\n"
            "    public static void initialize() {\n"
            "        RavenwoodSystemProperties.initialize();\n"
            "    }\n"
            "    public static boolean getBooleanStrict(String key, boolean def) {\n"
            "        if (!RavenwoodSystemProperties.isKeyAccessible(key, false)) {\n"
            "            throw new IllegalArgumentException(\"Read access to system property '\" + key + \"' denied via RavenwoodRule\");\n"
            "        }\n"
            "        String v = RavenwoodRuntimeNative.PROPS.get(key);\n"
            "        if (v == null) return def;\n"
            "        if (\"1\".equals(v) || \"y\".equals(v) || \"yes\".equals(v) || \"on\".equals(v) || \"true\".equals(v)) return true;\n"
            "        if (\"0\".equals(v) || \"n\".equals(v) || \"no\".equals(v) || \"off\".equals(v) || \"false\".equals(v)) return false;\n"
            "        return def;\n"
            "    }\n"
            "}\n"
        ),
    }
    for rel, body in stubs.items():
        p = src_dir / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(body)

    template = FIXTURE.with_name("gms_d2") / "D2PreferencesHostFixture.java.in"
    driver = src_dir / "D2PreferencesHostFixture.java"
    driver.write_text(
        template.read_text()
        .replace("@CONSTRUCTORS@", "\n".join(constructors))
        .replace("@GET_APP_INFO@", get_app_info[0])
        .replace("@CONTEXT_GATE@", gate_src)
        .replace("@CHECK_STORAGE_PATH@", check_path[0])
        .replace("@LOOKUP@", lookup[0])
    )
    classes = work / "classes"
    classes.mkdir(parents=True, exist_ok=True)
    subprocess.run([javac, "-d", str(classes), *map(str, sorted(src_dir.rglob("*.java")))], check=True)

    # 4. Native JNI bridge implementing android.os.SystemProperties.native_get_boolean
    #    (delegating directly into RavenwoodStrictBridge -> RavenwoodSystemProperties.isKeyAccessible).
    jni_cpp = work / "ravenwood_sysprop_jni.cpp"
    jni_cpp.write_text(
        '#include <jni.h>\n'
        'extern "C" JNIEXPORT jboolean JNICALL\n'
        'Java_android_os_SystemProperties_native_1get_1boolean__Ljava_lang_String_2Z(\n'
        '    JNIEnv* env, jclass, jstring key, jboolean def) {\n'
        '    jclass cls = env->FindClass("android/platform/test/ravenwood/RavenwoodStrictBridge");\n'
        '    if (!cls) return def;\n'
        '    jmethodID mid = env->GetStaticMethodID(cls, "getBooleanStrict", "(Ljava/lang/String;Z)Z");\n'
        '    if (!mid) return def;\n'
        '    return env->CallStaticBooleanMethod(cls, mid, key, def);\n'
        '}\n'
    )
    plat_inc = "darwin" if sys.platform == "darwin" else "linux"
    lib_ext = ".dylib" if sys.platform == "darwin" else ".so"
    jni_lib = work / f"libravenwood_sysprop_test{lib_ext}"
    subprocess.run([
        os.environ.get("CXX", "c++"), "-std=c++17", "-shared", "-fPIC",
        "-I", str(jdk_root / "include"),
        "-I", str(jdk_root / "include" / plat_inc),
        str(jni_cpp), "-o", str(jni_lib),
    ], check=True)
    return java, classes, rv_runtime, jni_lib


class D2DefaultOffTest(unittest.TestCase):
    def test_single_d2_master_switch_and_zero_legacy_m403_in_src(self):
        src_root = ROOT / "src"
        legacy_tokens = ("persist.oh.adapter.gms_m403", "persist.nanhaiplus.gms.")
        hits = []
        for path in sorted(src_root.rglob("*")):
            if not path.is_file():
                continue
            data = path.read_bytes()
            if b"\x00" in data:
                continue
            text = data.decode("utf-8", errors="ignore")
            for legacy in legacy_tokens:
                if legacy in text:
                    hits.append(f"{path.relative_to(ROOT)}: contains {legacy}")
        self.assertEqual(hits, [], "\n".join(hits))
        self.assertEqual(ZYGOTE_CFG_SRC.read_text(), ZYGOTE_CFG_OUT.read_text())
        self.assertIn('"rm /data/service/el1/public/zygote/props/persist.oh.adapter.gms_d2"', ZYGOTE_CFG_SRC.read_text())
        self.assertIn(
            '"write /data/service/el1/public/zygote/props/persist.oh.adapter.gms_d2 ${persist.oh.adapter.gms_d2}"',
            ZYGOTE_CFG_SRC.read_text(),
        )
        self.assertNotIn("persist.oh.adapter.gms_d2", CONFIG)
        # Reboot-required contract explicitly documented in both Java and zygote bootstrap.
        gms_feat = (ROOT / "src/framework/app-bridge/core/java/GmsD2Feature.java").read_text()
        self.assertIn("requires a device reboot", gms_feat)
        self.assertIn("requires a device reboot", BOOTSTRAP)
        # Item 1 static guard: handoff reader must never open directories (O_DIRECTORY / openat / open("/")).
        handoff_match = re.search(
            r"^bool readExactHandoff\(.*?^\}",
            BOOTSTRAP,
            re.M | re.S,
        )
        self.assertIsNotNone(handoff_match, "readExactHandoff helper missing from oh_zygote_bootstrap.cpp")
        handoff_body = handoff_match[0]
        self.assertNotIn("O_DIRECTORY", handoff_body, "handoff reader must not use O_DIRECTORY")
        self.assertNotIn("openat(", handoff_body, "handoff reader must not openat() directories")
        self.assertNotIn('open("/"', handoff_body, "handoff reader must not open(\"/\")")
        for req_tok in ("SYS_openat2", "kResolveNoSymlinks", "lseek(fd, 0, SEEK_CUR)",
                        "lstat(", "S_ISLNK", "O_NOFOLLOW", "O_NONBLOCK", "fstat(", "st_dev", "st_ino"):
            self.assertIn(req_tok, handoff_body, f"handoff reader missing required guard {req_tok}")

    def test_appspawn_policy31_d2_handoff_permissions(self):
        """Verify against shipped out/oh-service/policy.31 that appspawn holds all permissions
        required by readExactHandoff's Linux openat2(RESOLVE_NO_SYMLINKS)+lseek+read path
        (dir:search along /data/service/el1/public/zygote/props + file:{open,read}), and confirm
        why dir open/read and file/data_service_file getattr must NOT be required."""
        policy = ROOT / "out/oh-service/policy.31"
        checkpolicy = os.environ.get("CHECKPOLICY") or shutil.which("checkpolicy")
        if sys.platform != "linux" or not checkpolicy or not Path(checkpolicy).is_file() or not policy.is_file():
            return
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import cil_closure  # noqa: E402
        with tempfile.TemporaryDirectory() as td:
            cil_file = Path(td) / "policy.cil"
            subprocess.run([checkpolicy, "-b", "-M", "-C", str(policy), "-o", str(cil_file)],
                           check=True, capture_output=True)
            cil = cil_file.read_text()
        for dir_type in ("rootfs", "data_file", "data_service_file", "data_service_el1_file"):
            perms = set(cil_closure.query(cil, "appspawn", dir_type, "dir")["allowed_perms"])
            self.assertIn("search", perms, f"appspawn lacks dir:search on {dir_type}")
        file_perms = set(cil_closure.query(cil, "appspawn", "data_service_el1_file", "file")["allowed_perms"])
        self.assertTrue({"open", "read"}.issubset(file_perms),
                        f"appspawn lacks file:open/read on data_service_el1_file: {sorted(file_perms)}")
        # Confirm the exact policy.31 constraints that forbid directory open/read and file getattr:
        rootfs_perms = set(cil_closure.query(cil, "appspawn", "rootfs", "dir")["allowed_perms"])
        dsf_perms = set(cil_closure.query(cil, "appspawn", "data_service_file", "dir")["allowed_perms"])
        self.assertTrue({"open", "read"}.isdisjoint(rootfs_perms))
        self.assertTrue({"open", "read", "getattr"}.isdisjoint(dsf_perms))
        self.assertNotIn("getattr", file_perms)

    def test_oh_helpers_read_single_d2_master_switch(self):
        for patch in OH_D2_SERVICES:
            with self.subTest(service=patch.name):
                helpers = re.findall(r"^\+static inline bool IsGmsD2Enabled\(\) \{ (.*?) \}$",
                                     patch.read_text(), re.M)
                self.assertEqual(
                    helpers,
                    ['return OHOS::system::GetBoolParameter("persist.oh.adapter.gms_d2", false);'],
                )

    def test_appmgr_get_running_process_info_by_pid_real_entry_and_mutants(self):
        rel = "foundation/ability/ability_runtime/services/appmgr/src/app_mgr_service_inner.cpp"
        app_patch = (ROOT / "src/ohos_patches" / f"{rel}.patch").read_bytes()
        oh_env = os.environ.get("OH_ROOT")
        pristine_src = None
        if oh_env:
            oh_root = Path(oh_env)
            orig_path = oh_root / rel
            bak_path = oh_root / (rel + ".bak")
            if bak_path.is_file():
                pristine_src = bak_path.read_bytes()
            elif orig_path.is_file():
                pristine_src = orig_path.read_bytes()

        def run_appmgr_snippet(patched_text, label):
            start_marker = "#ifdef OH_ADAPTER_ANDROID\nstatic inline bool IsGmsD2Enabled()"
            idx = patched_text.index(start_marker)
            end_marker = "    return appRunningManager_->GetRunningProcessInfoByPid(pid, info);\n}"
            end_idx = patched_text.index(end_marker, idx) + len(end_marker)
            snippet = patched_text[idx:end_idx]
            with tempfile.TemporaryDirectory() as td:
                tdir = Path(td)
                (tdir / "appmgr_under_test.inc").write_text(snippet)
                driver = tdir / "driver.cpp"
                driver.write_text(
                    '#include <cassert>\n'
                    '#include <cstdint>\n'
                    '#include <cstdio>\n'
                    '#include <map>\n'
                    '#include <memory>\n'
                    '#include <string>\n'
                    '#include <vector>\n'
                    '#define HITRACE_METER_NAME(a, b) ((void)0)\n'
                    '#define TAG_LOGD(...) ((void)0)\n'
                    'static std::map<std::string, bool> gParams;\n'
                    'namespace OHOS { namespace system {\n'
                    'bool GetBoolParameter(const std::string& key, bool def) {\n'
                    '    auto it = gParams.find(key);\n'
                    '    return it == gParams.end() ? def : it->second;\n'
                    '}\n'
                    '} }\n'
                    'namespace OHOS { namespace AppExecFwk {\n'
                    'struct RunningProcessInfo {\n'
                    '    pid_t pid_ = 0;\n'
                    '    int32_t uid_ = 0;\n'
                    '    std::string processName_;\n'
                    '    uint32_t accessTokenId_ = 0;\n'
                    '    std::vector<std::string> bundleNames;\n'
                    '    bool isExiting = false;\n'
                    '};\n'
                    '} }\n'
                    'using OHOS::AppExecFwk::RunningProcessInfo;\n'
                    'enum class BundleType { APP_OH = 0, APP_ANDROID = 10 };\n'
                    'static constexpr int32_t ERR_OK = 0;\n'
                    'static constexpr int32_t ERR_PERMISSION_DENIED = -13;\n'
                    'static constexpr int32_t USER_SCALE = 200000;\n'
                    'struct ApplicationInfo { BundleType bundleType = BundleType::APP_ANDROID; };\n'
                    'struct AppRunningRecord {\n'
                    '    pid_t pid;\n'
                    '    int32_t uid;\n'
                    '    uint32_t tokenId;\n'
                    '    std::string procName;\n'
                    '    std::vector<std::string> bundles;\n'
                    '    std::shared_ptr<ApplicationInfo> appInfo;\n'
                    '    std::shared_ptr<ApplicationInfo> GetApplicationInfo() const { return appInfo; }\n'
                    '    int32_t GetUid() const { return uid; }\n'
                    '    pid_t GetPid() const { return pid; }\n'
                    '    uint32_t GetAccessTokenId() const { return tokenId; }\n'
                    '    std::string GetProcessName() const { return procName; }\n'
                    '    void GetBundleNames(std::vector<std::string>& out) const { out = bundles; }\n'
                    '    bool IsTerminating() const { return false; }\n'
                    '    bool IsKilling() const { return false; }\n'
                    '    bool GetRestartAppFlag() const { return false; }\n'
                    '    bool IsUserRequestCleaning() const { return false; }\n'
                    '};\n'
                    'struct IPCSkeleton {\n'
                    '    static int32_t GetCallingUid() { return 20010001; }\n'
                    '    static int32_t GetCallingPid() { return 1111; }\n'
                    '};\n'
                    'struct AppRunningManager {\n'
                    '    std::map<pid_t, std::shared_ptr<AppRunningRecord>> byPid;\n'
                    '    std::shared_ptr<AppRunningRecord> GetAppRunningRecordByPid(pid_t pid) const {\n'
                    '        auto it = byPid.find(pid);\n'
                    '        return it == byPid.end() ? nullptr : it->second;\n'
                    '    }\n'
                    '    int32_t GetRunningProcessInfoByPid(pid_t, OHOS::AppExecFwk::RunningProcessInfo&) const { return ERR_OK; }\n'
                    '};\n'
                    'struct AppMgrServiceInner {\n'
                    '    std::shared_ptr<AppRunningManager> appRunningManager_;\n'
                    '    mutable int permChecks = 0;\n'
                    '    bool allowPerm = false;\n'
                    '    bool CheckGetRunningInfoPermission() const { ++permChecks; return allowPerm; }\n'
                    '    int32_t GetRunningProcessInfoByPid(const pid_t pid, OHOS::AppExecFwk::RunningProcessInfo& info) const;\n'
                    '};\n'
                    '#include "appmgr_under_test.inc"\n'
                    'int main() {\n'
                    '    (void)&IsGmsD2Enabled;\n'
                    '    AppMgrServiceInner svc;\n'
                    '    svc.appRunningManager_ = std::make_shared<AppRunningManager>();\n'
                    '    auto appA = std::make_shared<ApplicationInfo>();\n'
                    '    svc.appRunningManager_->byPid[1111] = std::make_shared<AppRunningRecord>(\n'
                    '        AppRunningRecord{1111, 20010001, 0x1111, "com.example.client", {"com.example.client"}, appA});\n'
                    '    svc.appRunningManager_->byPid[2222] = std::make_shared<AppRunningRecord>(\n'
                    '        AppRunningRecord{2222, 20010002, 0x55AA1234, "com.google.android.gms", {"com.google.android.gms", "com.google.android.gsf"}, appA});\n'
                    '    // 1. Default OFF (unset): must run stock CheckGetRunningInfoPermission() and deny.\n'
                    '    gParams.clear();\n'
                    '    OHOS::AppExecFwk::RunningProcessInfo info{};\n'
                    '    if (svc.GetRunningProcessInfoByPid(2222, info) != ERR_PERMISSION_DENIED || svc.permChecks != 1 || info.accessTokenId_ != 0 || !info.bundleNames.empty()) return 11;\n'
                    '    // 2. Legacy persist.oh.adapter.gms_m403=true with gms_d2 unset: still must deny via stock check.\n'
                    '    gParams["persist.oh.adapter.gms_m403"] = true;\n'
                    '    info = {};\n'
                    '    if (svc.GetRunningProcessInfoByPid(2222, info) != ERR_PERMISSION_DENIED || svc.permChecks != 2 || info.accessTokenId_ != 0 || !info.bundleNames.empty()) return 12;\n'
                    '    // 3. Explicit persist.oh.adapter.gms_d2=false: must deny via stock check.\n'
                    '    gParams["persist.oh.adapter.gms_d2"] = false;\n'
                    '    info = {};\n'
                    '    if (svc.GetRunningProcessInfoByPid(2222, info) != ERR_PERMISSION_DENIED || svc.permChecks != 3) return 13;\n'
                    '    // 4. Explicit persist.oh.adapter.gms_d2=true: allows same-user APP_ANDROID peer query.\n'
                    '    gParams["persist.oh.adapter.gms_d2"] = true;\n'
                    '    info = {};\n'
                    '    if (svc.GetRunningProcessInfoByPid(2222, info) != ERR_OK || svc.permChecks != 3 || info.accessTokenId_ != 0x55AA1234 || info.bundleNames.size() != 2) return 14;\n'
                    '    // 5. Dynamic OH ON->OFF: immediately returns to stock permission check.\n'
                    '    gParams["persist.oh.adapter.gms_d2"] = false;\n'
                    '    info = {};\n'
                    '    if (svc.GetRunningProcessInfoByPid(2222, info) != ERR_PERMISSION_DENIED || svc.permChecks != 4) return 15;\n'
                    '    std::puts("APPMGR_REAL_ENTRY_PASS");\n'
                    '    return 0;\n'
                    '}\n'
                )
                bin_path = tdir / f"appmgr_{label}"
                subprocess.run(
                    [os.environ.get("CXX", "c++"), "-std=c++17", "-DOH_ADAPTER_ANDROID",
                     "-Wall", "-Werror", "-I", str(tdir), str(driver), "-o", str(bin_path)],
                    check=True,
                )
                return subprocess.run([str(bin_path)], capture_output=True, text=True)

        if pristine_src is not None:
            with tempfile.TemporaryDirectory() as tmp:
                twork = Path(tmp)
                target = twork / rel
                target.parent.mkdir(parents=True)
                target.write_bytes(pristine_src)
                subprocess.run(["git", "init", "-q"], cwd=twork, check=True)
                subprocess.run(["git", "apply", "-"], cwd=twork, input=app_patch, check=True)
                patched = target.read_text()
        else:
            # Host without OH_ROOT checkout: reconstruct the exact post-patch hunk from the patch file.
            hunk = app_patch.decode("utf-8").split("@@ -6742,", 1)[1]
            patched = "\n".join(
                line[1:] for line in hunk.splitlines()[1:] if line.startswith((" ", "+"))
            ) + "\n"

        base = run_appmgr_snippet(patched, "baseline")
        self.assertEqual(base.returncode, 0, base.stdout + base.stderr)
        self.assertIn("APPMGR_REAL_ENTRY_PASS", base.stdout)

        # Mutant A4-1 (Codex counterexample): keep IsGmsD2Enabled() helper, bypass it at GetRunningProcessInfoByPid().
        # Must compile cleanly (incl. Apple Clang -Wall -Werror) and fail at runtime on default-OFF check (rc=11).
        callsite_old = "    if (appRunningManager_ != nullptr && pid > 0 &&\n        IsGmsD2Enabled()) {"
        callsite_mut = "    if (appRunningManager_ != nullptr && pid > 0 &&\n        true) {"
        self.assertEqual(patched.count(callsite_old), 1)
        m1 = run_appmgr_snippet(patched.replace(callsite_old, callsite_mut, 1), "mutant_bypass_callsite")
        self.assertEqual(m1.returncode, 11, f"A4-1 callsite bypass mutant must fail default-OFF check (rc=11), got rc={m1.returncode}")

        # Mutant A4-2: helper reads legacy gms_m403 instead of gms_d2 -> must fail legacy-key check (rc=12).
        helper_old = 'OHOS::system::GetBoolParameter("persist.oh.adapter.gms_d2", false)'
        helper_mut = 'OHOS::system::GetBoolParameter("persist.oh.adapter.gms_m403", false)'
        self.assertEqual(patched.count(helper_old), 1)
        m2 = run_appmgr_snippet(patched.replace(helper_old, helper_mut, 1), "mutant_legacy_m403")
        self.assertEqual(m2.returncode, 12, f"A4-2 legacy m403 mutant must fail legacy-key check (rc=12), got rc={m2.returncode}")

    @unittest.skipUnless(os.environ.get("AOSP_ROOT"), "set AOSP_ROOT to check patched Ravenwood annotations")
    def test_dormant_preferences_lookup_keeps_ravenwood_helpers(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            apply_preferences_patches(work)
            context = (work / APP_PATH / "ContextImpl.java").read_text()
        # The new calls reachable with D2 off are the gate (both lookup overloads)
        # the warm-cache helper, and the named path storage guard.
        for declaration in (
            "static boolean d2StorageEnabled()",
            "private void checkD2StoragePath(File path)",
            "private SharedPreferences finishSharedPreferencesLookup(SharedPreferencesImpl sp, int mode)",
        ):
            with self.subTest(method=declaration):
                self.assertRegex(context, r"(?m)^    @RavenwoodKeep\n    " + re.escape(declaration) + r" \{")

    @unittest.skipUnless(os.environ.get("AOSP_ROOT"), "set AOSP_ROOT to test the patched preferences")
    def test_preferences_strict_ravenwood_default_off_and_mutant(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            apply_preferences_patches(work)
            context = (work / APP_PATH / "ContextImpl.java").read_text()
            preferences = (work / APP_PATH / "SharedPreferencesImpl.java").read_text()
            gate = re.search(r"^    static boolean d2StorageEnabled\(\) \{\n.*?^    \}", context, re.M | re.S)
            self.assertIsNotNone(gate)
            self.assertIn('android.os.SystemProperties.getBoolean("persist.oh.adapter.gms_d2", false)', gate[0])
            self.assertIn("catch (IllegalArgumentException", gate[0])

            # 1. Baseline: strict Ravenwood using unmodified AOSP SystemProperties + RavenwoodSystemProperties.
            java, classes, rv_runtime, jni_lib = build_ravenwood_context_harness(work / "base", context, preferences)
            for label, pertest in (("default-off", None), ("legacy-m403-true", "persist.oh.adapter.gms_m403=true\n")):
                with self.subTest(case=label):
                    cmd = [
                        java,
                        f"-Dtest.ravenwood.runtime={rv_runtime}",
                        f"-Dtest.ravenwood.jni={jni_lib}",
                    ]
                    if pertest is not None:
                        pt = work / f"pertest-{label}.prop"
                        pt.write_text(pertest)
                        cmd.append(f"-Dtest.ravenwood.pertest={pt}")
                    cmd.extend(["-cp", str(classes), "D2PreferencesHostFixture", "ravenwood-strict"])
                    result = subprocess.run(cmd, capture_output=True, text=True)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertIn("RAVENWOOD STRICT DEFAULT OFF PASS", result.stdout)

            # 2. A1 Mutant: remove IllegalArgumentException catch in d2StorageEnabled() -> strict Ravenwood MUST FAIL.
            unguarded_gate = (
                "    static boolean d2StorageEnabled() {\n"
                '        return android.os.SystemProperties.getBoolean("persist.oh.adapter.gms_d2", false);\n'
                "    }"
            )
            m_java, m_classes, m_rv_runtime, m_jni_lib = build_ravenwood_context_harness(
                work / "mutant", context, preferences, gate_override=unguarded_gate,
            )
            m_res = subprocess.run(
                [
                    m_java,
                    f"-Dtest.ravenwood.runtime={m_rv_runtime}",
                    f"-Dtest.ravenwood.jni={m_jni_lib}",
                    "-cp", str(m_classes), "D2PreferencesHostFixture", "ravenwood-strict",
                ],
                capture_output=True, text=True,
            )
            self.assertNotEqual(m_res.returncode, 0, "A1 unguarded d2StorageEnabled mutant SURVIVED strict Ravenwood")
            self.assertIn("IllegalArgumentException", m_res.stderr)

    @unittest.skipUnless(os.environ.get("AOSP_ROOT"), "set AOSP_ROOT to test reboot ON->OFF end-to-end")
    def test_d2_reboot_on_to_off_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            apply_preferences_patches(work)
            context = (work / APP_PATH / "ContextImpl.java").read_text()
            preferences = (work / APP_PATH / "SharedPreferencesImpl.java").read_text()
            java, classes, rv_runtime, jni_lib = build_ravenwood_context_harness(work / "ctx", context, preferences)
            bootstrap_bin = compile_bootstrap_binary(work / "bootbin")

            def run_boot(boot_name, oh_d2_value):
                bdir = work / boot_name
                (bdir / "oh").mkdir(parents=True)
                (bdir / "build.prop").write_text(CONFIG)
                (bdir / "oh" / "ro.product.model").write_text("fixture-model")
                if oh_d2_value is not None:
                    (bdir / "oh" / "persist.oh.adapter.gms_d2").write_text(oh_d2_value)
                seeded = subprocess.run([str(bootstrap_bin), "4096"], cwd=bdir, capture_output=True, text=True, check=True)
                return props(seeded.stdout)

            # Boot 1 (OH param ON): zygote seeds persist.oh.adapter.gms_d2=true -> ContextImpl runs D2 ON.
            boot1 = run_boot("boot1-on", "true")
            self.assertEqual(boot1.get("persist.oh.adapter.gms_d2"), "true")
            pt1 = work / "boot1.prop"
            pt1.write_text(f"persist.oh.adapter.gms_d2={boot1['persist.oh.adapter.gms_d2']}\n")
            r1 = subprocess.run(
                [java, f"-Dtest.ravenwood.runtime={rv_runtime}", f"-Dtest.ravenwood.jni={jni_lib}",
                 f"-Dtest.ravenwood.pertest={pt1}", "-cp", str(classes), "D2PreferencesHostFixture", "boot-state", "on"],
                capture_output=True, text=True,
            )
            self.assertEqual(r1.returncode, 0, r1.stdout + r1.stderr)
            self.assertIn("BOOT STATE ON PASS", r1.stdout)

            # Boot 2 (reboot after OH param set false OR unset): fresh zygote boot job leaves key ABSENT (OFF) -> ContextImpl OFF.
            for label, oh_val in (("boot2-reboot-false", "false"), ("boot2-reboot-unset", None)):
                with self.subTest(reboot=label):
                    boot2 = run_boot(label, oh_val)
                    self.assertNotIn("persist.oh.adapter.gms_d2", boot2)
                    pt2 = work / f"{label}.prop"
                    pt2.write_text("")
                    r2 = subprocess.run(
                        [java, f"-Dtest.ravenwood.runtime={rv_runtime}", f"-Dtest.ravenwood.jni={jni_lib}",
                         f"-Dtest.ravenwood.pertest={pt2}", "-cp", str(classes), "D2PreferencesHostFixture", "boot-state", "off"],
                        capture_output=True, text=True,
                    )
                    self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
                    self.assertIn("BOOT STATE OFF PASS", r2.stdout)


class IdentityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.binary = compile_bootstrap_binary(Path(temp.name))

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        (self.work / "oh").mkdir()

    def seed(self, config="", oh=None, page=4096):
        (self.work / "build.prop").write_text(config)
        for key, value in (oh or {}).items():
            (self.work / "oh" / key).write_text(value)
        run = subprocess.run([str(self.binary), str(page)], cwd=self.work, capture_output=True,
                             text=True, check=True)
        return props(run.stdout)

    def test_published_properties(self):
        oh = {"ro.product." + key: "oh-" + key for key in ("brand", "name", "device", "model", "manufacturer")}
        oh["ro.build.type"] = "userdebug"
        actual = self.seed(CONFIG, oh=oh)
        vendor = {k.replace("ro.product.", "ro.product.vendor."): v for k, v in oh.items()
                  if k.startswith("ro.product.")}
        expected = {**props(CONFIG), **oh, **vendor,
                    "ro.surface_flinger.supports_background_blur": "1",
                    "ro.product.build.16k_page.enabled": "false",
                    "ro.build.fingerprint": "oh-brand/oh-name/oh-device:"
                    + props(CONFIG)["ro.build.version.release_or_codename"] + "/" + props(CONFIG)["ro.build.id"] + "/"
                    + props(CONFIG)["ro.build.version.incremental"] + ":userdebug/unknown"}
        self.assertEqual(actual, expected)
        excluded = {"ro.build." + field for field in ("date", "date.utc", "user", "host", "flavor", "description")}
        excluded.update(("ro.treble.enabled", "ro.build.tags", "ro.debuggable", "ro.secure",
                         "ro.system.build.fingerprint", "ro.boot.verifiedbootstate", "ro.boot.flash.locked"))
        self.assertTrue(excluded.isdisjoint(actual), excluded.intersection(actual))
        self.assertFalse(any("attestation" in k or k.startswith(("ro.boot.vbmeta.", "ro.product.system.")) for k in actual))
        for key, value in {**BOOT_DEFAULTS, **CONSTANTS}.items():
            self.assertEqual(actual[key], value)

    def test_d2_property_dual_state_seeding(self):
        key = "persist.oh.adapter.gms_d2"
        poisoned_config = CONFIG + "\npersist.oh.adapter.gms_d2=true\npersist.oh.adapter.gms_m403=true\n"
        # Absent, false, empty, whitespace-padded (rejected by OH GetBoolParameter & AOSP ParseBool),
        # unexpanded placeholder, garbage, legacy gms_m403, AND build.prop presetting gms_d2=true
        # must all allow zygote to continue startup (rc=0) with persist.oh.adapter.gms_d2 ABSENT (default OFF,
        # matching main's clean property snapshot).
        for cfg_label, cfg in (("clean-build.prop", CONFIG), ("poisoned-build.prop", poisoned_config)):
            for disabled in (
                None, "", "\n", "false", "0", "n", "no", "off", "true1",
                "true ", " true", "true\n", "1 ", "${persist.oh.adapter.gms_d2}",
            ):
                with self.subTest(cfg=cfg_label, disabled=disabled):
                    derived = self.work / "oh" / key
                    if disabled is None:
                        derived.unlink(missing_ok=True)
                    else:
                        derived.write_text(disabled)
                    actual = self.seed(
                        cfg,
                        oh={"ro.product.model": "fixture-model", "persist.oh.adapter.gms_m403": "true"},
                    )
                    self.assertEqual(actual["ro.product.model"], "fixture-model")
                    self.assertNotIn(key, actual, f"{cfg_label}/{disabled!r} must leave {key} absent (OFF)")
                    self.assertNotIn("persist.oh.adapter.gms_m403", actual)
        # Match OHOS param_wrapper.cpp & AOSP parsebool.cpp exact truthy tokens (OH init DoWrite emits exact bytes).
        for enabled in ("1", "y", "yes", "on", "true"):
            with self.subTest(enabled=enabled):
                actual = self.seed(CONFIG, oh={"ro.product.model": "fixture-model", key: enabled})
                self.assertEqual(actual["ro.product.model"], "fixture-model")
                self.assertEqual(actual.get(key), "true")

        # Anomalous handoff paths (oversized incl. whitespace-padded, FIFO without writer with bounded timeout,
        # directory EISDIR, leaf symlink ELOOP, props directory itself a symlink ELOOP, EACCES) even combined
        # with poisoned build.prop must NEVER hang or keep ON: zygote continues startup (rc=0) with key ABSENT (OFF).
        def run_bootstrap_checked(label, timeout=5):
            (self.work / "build.prop").write_text(poisoned_config)
            res = subprocess.run(
                [str(self.binary), "4096"], cwd=self.work, capture_output=True, text=True, timeout=timeout,
            )
            self.assertEqual(res.returncode, 0, f"{label}: zygote must continue startup: {res.stderr}")
            published = props(res.stdout)
            self.assertNotIn(key, published, f"{label}: must leave {key} absent (OFF), got {published.get(key)!r}")
            self.assertNotIn("persist.oh.adapter.gms_m403", published)

        derived = self.work / "oh" / key
        (self.work / "oh" / "ro.product.model").write_text("fixture-model")
        for label, payload in (("oversized-x", "x" * 4097), ("oversized-padded-true", "true" + " " * 4093)):
            with self.subTest(failclosed=label):
                derived.write_text(payload)
                run_bootstrap_checked(label)

        # FIFO with no writer: O_NONBLOCK prevents open() hang; timeout=5 enforces bounded completion.
        with self.subTest(failclosed="fifo-no-writer"):
            derived.unlink(missing_ok=True)
            os.mkfifo(derived)
            try:
                run_bootstrap_checked("fifo-no-writer", timeout=5)
            finally:
                derived.unlink(missing_ok=True)

        # Directory at leaf path (EISDIR).
        with self.subTest(failclosed="leaf-dir"):
            derived.mkdir()
            try:
                run_bootstrap_checked("leaf-dir")
            finally:
                derived.rmdir()

        # Leaf symlink pointing to a regular file containing "true" (ELOOP).
        with self.subTest(failclosed="leaf-symlink"):
            target = self.work / "d2_target"
            target.write_text("true")
            derived.symlink_to(target)
            try:
                run_bootstrap_checked("leaf-symlink")
            finally:
                derived.unlink()

        # props directory itself replaced with a symlink to an attacker directory holding "true" (openat O_NOFOLLOW ELOOP).
        with self.subTest(failclosed="props-dir-symlink"):
            evil_dir = self.work / "evil_props"
            evil_dir.mkdir()
            (evil_dir / key).write_text("true")
            (evil_dir / "ro.product.model").write_text("fixture-model")
            real_oh = self.work / "oh"
            backup_oh = self.work / "oh_real_backup"
            real_oh.rename(backup_oh)
            real_oh.symlink_to(evil_dir)
            try:
                run_bootstrap_checked("props-dir-symlink")
            finally:
                real_oh.unlink()
                backup_oh.rename(real_oh)

        # EACCES unreadable handoff file.
        if os.geteuid() != 0:
            with self.subTest(failclosed="eacces"):
                derived.write_text("true")
                os.chmod(derived, 0)
                try:
                    run_bootstrap_checked("eacces")
                finally:
                    os.chmod(derived, 0o600)

    def test_build_id_in_fingerprint(self):
        actual = self.seed(CONFIG)
        self.assertEqual(actual["ro.build.id"], "CP2A.260605.016")
        _, version_fields, _ = actual["ro.build.fingerprint"].split(":")
        _, build_id, _ = version_fields.split("/")
        self.assertEqual(build_id, "CP2A.260605.016")

    def test_missing_and_empty(self):
        actual = self.seed("ro.build.id=\nro.build.fingerprint=\n", oh={"ro.product.brand": "\n"})
        self.assertEqual(actual["ro.build.fingerprint"], "unknown/unknown/unknown:unknown/unknown/unknown:unknown/unknown")
        self.assertFalse(any(k.startswith("ro.product.vendor.") for k in actual))

    def test_oh_type_fallback(self):
        actual = self.seed(oh={"ro.build.type": "OpenHarmony", "oh.vendor.build.type": "eng"})
        self.assertEqual(actual["ro.build.type"], "eng")
        self.assertTrue(actual["ro.build.fingerprint"].endswith(":eng/unknown"))

    def test_existing_fingerprint_matching_components_kept(self):  # #190 r6: agrees with components
        # a supplied fingerprint whose fields equal the published components is published verbatim
        # (the component-derived value is byte-identical, so nothing changes)
        value = "Brand/name/dev:17/ID/inc:user/release-keys"  # < 92, already valid
        cfg = prop_text({"ro.build.version.release_or_codename": "17", "ro.build.id": "ID",
                         "ro.build.version.incremental": "inc", "ro.build.type": "user",
                         "ro.build.tags": "release-keys", "ro.build.fingerprint": value})
        oh = {"ro.product.brand": "Brand", "ro.product.name": "name", "ro.product.device": "dev"}
        self.assertEqual(self.seed(cfg, oh=oh)["ro.build.fingerprint"], value)

    def test_existing_fingerprint_mismatch_derived(self):  # #190 r6: CTS fingerprint/Build.* consistency
        # a supplied fingerprint that disagrees with the components is NOT published; the honest
        # component-derived fingerprint wins, so it stays consistent with Build.BRAND/PRODUCT/DEVICE/ID
        cfg = prop_text({"ro.build.id": "NEW", "ro.build.version.release_or_codename": "17",
                         "ro.build.version.incremental": "inc", "ro.build.type": "user",
                         "ro.build.tags": "release-keys",
                         "ro.build.fingerprint": "old/old/old:17/OLD/inc:user/release-keys"})
        oh = {"ro.product.brand": "new", "ro.product.name": "new", "ro.product.device": "new"}
        actual = self.seed(cfg, oh=oh)
        self.assertEqual(actual["ro.build.fingerprint"], "new/new/new:17/NEW/inc:user/release-keys")
        self.assertEqual(actual["ro.product.brand"], "new")   # the components are the published identity
        self.assertEqual(actual["ro.build.id"], "NEW")

    def test_build_tags_comma_list(self):  # #190 r6: ro.build.tags is a comma-separated CTS list
        oh = {"ro.product.brand": "b", "ro.product.name": "n", "ro.product.device": "d"}
        cfg = prop_text({"ro.build.version.release_or_codename": "17", "ro.build.id": "ID",
                         "ro.build.version.incremental": "inc", "ro.build.type": "user",
                         "ro.build.tags": "release-keys,debug"})
        actual = self.seed(cfg, oh=oh)
        self.assertEqual(actual.get("ro.build.tags"), "release-keys,debug")    # kept, not dropped to unknown
        self.assertTrue(actual["ro.build.fingerprint"].endswith(":user/release-keys,debug"),
                        actual["ro.build.fingerprint"])                        # and valid in the fingerprint
        # a reserved char (other than comma) or an empty token is still refused
        self.assertNotIn("ro.build.tags", self.seed(prop_text({"ro.build.tags": "a/b"})))
        self.assertNotIn("ro.build.tags", self.seed(prop_text({"ro.build.tags": "a,,b"})))
        self.assertNotIn("ro.build.tags", self.seed(prop_text({"ro.build.tags": "a,"})))

    def test_long_values_refused(self):  # #190 r1 C1: nothing published would truncate under classic get
        actual = self.seed("ro.build.fingerprint=" + "a" * 150 + "\nro.product.model=" + "b" * 150 + "\n")
        self.assertTrue(all(len(v) < 92 for v in actual.values()),
                        [k for k, v in actual.items() if len(v) >= 92])
        self.assertNotEqual(actual.get("ro.build.fingerprint"), "a" * 150)  # not preserved long
        self.assertNotIn("ro.product.model", actual)                        # refused at load

    def test_reserved_char_component_not_published(self):  # #190 r1 C2 / r2 C1
        actual = self.seed(oh={"ro.product.brand": "foo/bar", "ro.product.name": "n", "ro.product.device": "d"})
        self.assertNotIn("ro.product.brand", actual)              # a reserved-char identity is not published raw
        self.assertNotIn("ro.product.vendor.brand", actual)       # nor its vendor mirror
        # the fingerprint is derived with brand=unknown (honest), never from the malformed raw value
        self.assertTrue(actual["ro.build.fingerprint"].startswith("unknown/n/d:"), actual["ro.build.fingerprint"])
        # a model with a space is identity but not a fingerprint field -> kept
        self.assertEqual(self.seed(oh={"ro.product.model": "Pixel 8 Pro"})["ro.product.model"], "Pixel 8 Pro")

    def test_long_nonidentity_value_kept(self):  # #190 r2 C2: non-identity ro.* keeps long-property behavior
        actual = self.seed(oh={"ro.build.display.id": "d" * 100})
        self.assertEqual(actual.get("ro.build.display.id"), "d" * 100)

    CTS_FP = re.compile(r"^[0-9A-Za-z._-]+/[0-9A-Za-z._-]+/[0-9A-Za-z._-]+:[0-9A-Za-z._-]+/"
                        r"[0-9A-Za-z._-]+/[0-9A-Za-z._-]+:[0-9A-Za-z._-]+/[0-9A-Za-z._-]+$")

    def test_fingerprint_input_charset_whole_class(self):  # #190 r3: every deriveFingerprint input
        # one bad value per key; the bad prop must be absent, and the published fingerprint (if any)
        # must match the CTS regex -- i.e. the raw bad value never reaches a prop or the fingerprint.
        oh_keys = ["ro.product.brand", "ro.product.name", "ro.product.device"]
        build_keys = ["ro.build.version.release_or_codename", "ro.build.id",
                      "ro.build.version.incremental", "ro.build.type", "ro.build.tags"]
        for key in oh_keys + build_keys:
            actual = self.seed(("%s=a/b\n" % key) if key in build_keys else "",
                               oh={key: "a/b"} if key in oh_keys else None)
            self.assertNotIn(key, actual, "%s=a/b was published raw" % key)
            self.assertNotIn(key.replace("ro.product.", "ro.product.vendor."), actual)
            fp = actual.get("ro.build.fingerprint")
            self.assertTrue(fp is None or self.CTS_FP.match(fp), "fingerprint not CTS for bad %s: %r" % (key, fp))

    def test_malformed_existing_fingerprint_rederived(self):  # #190 r3: preserve only a CTS-valid fingerprint
        actual = self.seed("ro.build.fingerprint=a/b\n")
        self.assertNotEqual(actual.get("ro.build.fingerprint"), "a/b")   # the malformed one is refused
        fp = actual.get("ro.build.fingerprint")
        self.assertTrue(fp is None or self.CTS_FP.match(fp), fp)         # a derived one is CTS-valid

    def test_partition_fingerprints_gated(self):  # #190 r5: ro.<partition>.build.fingerprint
        # Build.getFingerprintedPartitions reads each of these; all get the full-fingerprint gate.
        valid = "Brand/name/dev:17/ID/inc:user/release-keys"           # CTS-well-formed, < 92
        overlong = "b" * 80 + "/n/d:r/i/c:user/t"                      # CTS shape but >= 92 chars
        for part in ("vendor", "odm", "product", "system", "system_ext", "bootimage"):
            key = "ro.%s.build.fingerprint" % part
            with self.subTest(part=part):
                self.assertEqual(self.seed(prop_text({key: valid}))[key], valid)   # kept as is
                self.assertNotIn(key, self.seed(prop_text({key: "a/b"})))           # malformed refused
                self.assertNotIn(key, self.seed(prop_text({key: overlong})))        # overlong refused

    def test_version_release_codename_gated(self):  # #190 r5: deriveFingerprint reads release/codename
        for key in ("ro.build.version.release", "ro.build.version.codename"):
            with self.subTest(key=key):
                # a CTS-charset value is kept; a reserved-char one is refused (never published raw)
                self.assertEqual(self.seed(prop_text({key: "15"}))[key], "15")
                self.assertNotIn(key, self.seed(prop_text({key: "a/b"})))

    def test_fingerprint_aggregate_bound(self):  # #190 r5: composed fingerprint must fit PROP_VALUE_MAX
        build = {"ro.build.version.release_or_codename": "r", "ro.build.id": "i",
                 "ro.build.version.incremental": "c", "ro.build.type": "eng", "ro.build.tags": "t"}
        oh = {"ro.product.name": "n", "ro.product.device": "d"}
        # brand=75 -> composed fingerprint is exactly 91 chars -> published normally
        fit = self.seed(prop_text(build), oh={**oh, "ro.product.brand": "b" * 75})
        self.assertEqual(len(fit["ro.build.fingerprint"]), 91)
        self.assertEqual(fit["ro.product.brand"], "b" * 75)
        # brand=76 -> composed would be 92 -> all derive components withheld, no fingerprint, so
        # Java's deriveFingerprint can only rebuild a short all-"unknown" value, never an overlong one.
        over = self.seed(prop_text(build), oh={**oh, "ro.product.brand": "b" * 76})
        self.assertNotIn("ro.build.fingerprint", over)
        for key in list(build) + list(oh) + ["ro.product.brand"]:
            self.assertNotIn(key, over, "%s published despite fingerprint overflow" % key)

    def test_oversized_oh_file_not_published(self):  # #190 r1 C3
        actual = self.seed(oh={"ro.product.model": "m" * 5000})
        self.assertNotIn("ro.product.model", actual)
        self.assertNotIn("ro.product.vendor.model", actual)
        # a non-identity oversized OH value is guarded only by readTrimmed's size cap
        nonid = self.seed(oh={"ro.product.cpu.abilist": "x" * 5000})
        self.assertNotIn("ro.product.cpu.abilist", nonid)

    def test_page_size_seeds_16k_flag(self):  # #190 r1 C4: deployed path seeds the flag from the real page size
        self.assertEqual(self.seed(page=4096).get("ro.product.build.16k_page.enabled"), "false")
        self.assertEqual(self.seed(page=16384).get("ro.product.build.16k_page.enabled"), "true")

    def test_full_components_and_page_size(self):
        brand = "brand"
        config = prop_text({"ro.product.brand": brand, "ro.product.name": "p", "ro.product.device": "d",
                            "ro.build.version.release_or_codename": "r", "ro.build.id": "i",
                            "ro.build.version.incremental": "n", "ro.build.type": "eng", "ro.build.tags": "t"})
        for enabled, page, name in (("true", 4096, "p"), ("false", 16384, "p"), ("true", 16384, "p_16kb")):
            with self.subTest(enabled=enabled, page=page):
                actual = self.seed(config + f"ro.product.build.16k_page.enabled={enabled}\n", page=page)
                self.assertEqual(actual["ro.build.fingerprint"], f"{brand}/{name}/d:r/i/n:eng/t")

    def test_cutils_bool_tokens(self):
        key = "ro.product.build.16k_page.enabled"
        for token in ("1", "y", "yes", "on", "true", "0", "n", "no", "off", "false", "YES", ""):
            with self.subTest(token=token):
                actual = self.seed(prop_text({key: token}), page=16384)
                self.assertEqual("_16kb/" in actual["ro.build.fingerprint"],
                                 token in ("1", "y", "yes", "on", "true"))
                with_true_default = subprocess.check_output([self.binary, "16384", key],
                                                            cwd=self.work, text=True).strip()
                self.assertEqual(with_true_default,
                                 "false" if token in ("0", "n", "no", "off", "false") else "true")

    def test_property_value_max(self):
        key = "persist.test.value"
        self.assertEqual(self.seed(prop_text({key: "a" * 91}))[key], "a" * 91)
        with self.assertRaises(subprocess.CalledProcessError) as rejected:
            self.seed(prop_text({key: "a" * 92}))
        self.assertEqual(rejected.exception.returncode, 1)
        self.assertEqual(self.seed(prop_text({"ro.test.value": "a" * 92}))["ro.test.value"], "a" * 92)

    @unittest.skipUnless(os.environ.get("AOSP_ROOT"), "set AOSP_ROOT to verify upstream sources")
    def test_upstream_contract(self):
        aosp = Path(os.environ["AOSP_ROOT"])
        init = (aosp / "system/core/init/property_service.cpp").read_text()
        gen = (aosp / "build/soong/scripts/gen_build_prop.py").read_text()
        for key, value in BOOT_DEFAULTS.items():
            self.assertRegex(init, r'\{\s*"ro\.boot\.\w+",\s*"' + re.escape(key) + r'",\s*"' + re.escape(value) + '"')
        for key, value in CONSTANTS.items():
            self.assertIn(f'props.append("{key}={value}")', gen)
        java = (aosp / "frameworks/base/core/java/android/os/Build.java").read_text()
        derive = java.split("private static String deriveFingerprint() {", 1)[1].split("return finger;", 1)[0]
        self.assertIn('String finger = SystemProperties.get("ro.build.fingerprint");', derive)
        self.assertIn("if (TextUtils.isEmpty(finger))", derive)


if __name__ == "__main__":
    unittest.main()
