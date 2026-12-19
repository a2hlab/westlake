#!/usr/bin/env python3
# host-suite: darwin-safe
"""Host test: zygote-x hands apps the environment AOSP's init hands its zygote (R-ADP-105).

1. seedEnvironment, compiled from oh_zygote_bootstrap.cpp as it is (the function text and its constants cut out of
   the file), run on the host: every name AOSP's init hands the zygote -- PATH, the ten init.environ.rc exports and
   the four derive_classpath exports -- is set (DOWNLOAD_CACHE: OH init.cfg's, not set here) (getenv != NULL), to this layout's value; the two
   system-server classpaths are "" (not NULL: no system_server here, [PARTIAL]).
2. zygote.cfg: no env block (B′: the zygote launcher builds the environment from oh_zygote_env.h, the tables
   seedEnvironment uses too; host_zygote_launcher_test.py covers the launcher), the /data/cache boot-job rules, and the
   deployed copy byte for byte.
3. With AOSP_ROOT set: the expected name list is the one in AOSP's own init.environ.rc.in / init.rc /
   derive_classpath.cpp, and the AT_SECURE list the one in bionic libc_init_common.cpp.
Run: python3 tool/tests/host_zygote_env_test.py
"""
import json, os, re, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = (ROOT / "src/framework/zygote-x/src/oh_zygote_bootstrap.cpp").read_text()
CFG = json.loads((ROOT / "src/framework/zygote-x/config/zygote.cfg").read_text())
AOSP = os.environ.get("AOSP_ROOT")
passed = failed = 0


def check(name, got, want):
    global passed, failed
    if got == want:
        passed += 1
    else:
        failed += 1
        print("FAIL %s: got %r want %r" % (name, got, want))


# AOSP 17 init: init.environ.rc.in:3-12, init.rc:431, derive_classpath.cpp:217-224 (order kept)
INIT_EXPORTS = ["ANDROID_BOOTLOGO", "ANDROID_ROOT", "ANDROID_ASSETS", "ANDROID_DATA", "ANDROID_STORAGE",
                "ANDROID_ART_ROOT", "ANDROID_I18N_ROOT", "ANDROID_TZDATA_ROOT", "EXTERNAL_STORAGE", "ASEC_MOUNTPOINT"]
CLASSPATH = ["BOOTCLASSPATH", "DEX2OATBOOTCLASSPATH", "SYSTEMSERVERCLASSPATH", "STANDALONE_SYSTEMSERVER_JARS"]
AOSP_NAMES = ["PATH"] + INIT_EXPORTS + ["DOWNLOAD_CACHE"] + CLASSPATH
# this layout's values (ANDROID_ROOT and the APEX roots are the pre-existing /system/android mapping)
WANT = {"PATH": "/system/bin:/system/android/bin", "ANDROID_BOOTLOGO": "1", "ANDROID_ROOT": "/system/android", "ANDROID_ASSETS": "/system/android/app",
        "ANDROID_DATA": "/data", "ANDROID_STORAGE": "/storage", "ANDROID_ART_ROOT": "/system/android",
        "ANDROID_I18N_ROOT": "/system/android", "ANDROID_TZDATA_ROOT": "/system/android",
        "EXTERNAL_STORAGE": "/sdcard", "ASEC_MOUNTPOINT": "/mnt/asec", "DOWNLOAD_CACHE": "/data/cache",
        "SYSTEMSERVERCLASSPATH": "", "STANDALONE_SYSTEMSERVER_JARS": ""}
# bionic libc_init_common.cpp:302-336 (AOSP 17)
UNSAFE = {"ANDROID_DNS_MODE", "GCONV_PATH", "GETCONF_DIR", "HOSTALIASES", "JE_MALLOC_CONF", "LD_AOUT_LIBRARY_PATH",
          "LD_AOUT_PRELOAD", "LD_AUDIT", "LD_CONFIG_FILE", "LD_DEBUG", "LD_DEBUG_OUTPUT", "LD_DYNAMIC_WEAK", "LD_HWASAN",
          "LD_LIBRARY_PATH", "LD_ORIGIN_PATH", "LD_PRELOAD", "LD_PROFILE", "LD_SHOW_AUXV", "LD_USE_LOAD_BIAS",
          "LIBC_DEBUG_MALLOC_OPTIONS", "LIBC_HOOKS_ENABLE", "LOCALDOMAIN", "LOCPATH", "MALLOC_CHECK_", "MALLOC_CONF",
          "MALLOC_TRACE", "NIS_PATH", "NLSPATH", "RESOLV_HOST_CONF", "RES_OPTIONS", "SCUDO_OPTIONS", "TMPDIR", "TZDIR"}

if AOSP:
    a = Path(AOSP)
    env_rc = (a / "system/core/rootdir/init.environ.rc.in").read_text()
    check("AOSP init.environ.rc.in exports", re.findall(r"^\s*export (\S+) ", env_rc, re.M), INIT_EXPORTS)
    check("AOSP init.rc DOWNLOAD_CACHE", "export DOWNLOAD_CACHE /data/cache" in (a / "system/core/rootdir/init.rc").read_text(), True)
    dc = (a / "packages/modules/SdkExtensions/derive_classpath/derive_classpath.cpp").read_text()
    check("AOSP derive_classpath exports", re.findall(r'"export (\w+) "', dc), CLASSPATH)
    lic = (a / "bionic/libc/bionic/libc_init_common.cpp").read_text()
    blk = lic.split("UNSAFE_VARIABLE_NAMES[] = {", 1)[1].split("};", 1)[0]
    check("AOSP bionic AT_SECURE list", set(re.findall(r'"(\w+)"', blk)), UNSAFE)
else:
    print("AOSP_ROOT not set: the AOSP name lists are this file's copies (cross-check skipped)")

# 1. seedEnvironment, compiled from the source
fn = re.search(r"\nvoid seedEnvironment\(\) \{\n.*?\n\}\n", SRC, re.S)
# the constants come from oh_zygote_env.h (B′, shared with the launcher): the bootstrap's using-declarations of them
uses = re.findall(r"^using oh_zygote_env::(k\w+);", SRC, re.M)
need = sorted(set(re.findall(r"\bk[A-Z]\w+", fn.group(0))) - {"kPath", "kInitEnvironExports", "kClasspathExports", "kIcuData"}) if fn else []
check("seedEnvironment found, its constants are oh_zygote_env.h's", (bool(fn), sorted(n for n in uses if n in need)), (True, need))
with tempfile.TemporaryDirectory() as d:
    c = Path(d) / "seed.cpp"
    c.write_text("#include <cstdio>\n#include <cstdlib>\n#include \"oh_zygote_env.h\"\n"
                 + "".join("using oh_zygote_env::%s;\n" % n for n in uses)
                 + fn.group(0)
                 + "int main(int argc, char** argv) {\n  seedEnvironment();\n"
                   "  for (int i = 1; i < argc; ++i) { const char* v = getenv(argv[i]);\n"
                   "    if (v) std::printf(\"%s=[%s]\\n\", argv[i], v); else std::printf(\"%s NULL\\n\", argv[i]); }\n}\n")
    b = subprocess.run(["c++", "-std=c++17", "-Wall", "-Werror", "-I", str(ROOT / "src/framework/zygote-x/src"), "-o", str(Path(d) / "seed"), str(c)],
                       capture_output=True, text=True)
    check("seedEnvironment compiles on the host", (b.returncode, b.stderr[:300]), (0, ""))
    if b.returncode:
        print("passed=%d failed=%d" % (passed, failed)); print("host_zygote_env_test: FAIL"); sys.exit(1)
    r = subprocess.run([str(Path(d) / "seed")] + AOSP_NAMES, capture_output=True, text=True, env={})
    got = dict(re.match(r"^(\w+)(?:=\[(.*)\]| (NULL))$", l).groups()[:2] for l in r.stdout.splitlines())
# DOWNLOAD_CACHE: OH init.cfg exports it with AOSP's value (oh base/startup/init/services/etc/init.cfg:69; on the
# zygote's stack per board read C641): zygote-x must not set it
check("seed: DOWNLOAD_CACHE left to OH init", got.get("DOWNLOAD_CACHE"), None)
for n in AOSP_NAMES:
    if n == "DOWNLOAD_CACHE":
        continue
    if n in WANT:
        check("seed: %s" % n, got.get(n), WANT[n])
    else:
        check("seed: %s set (non-empty)" % n, bool(got.get(n)), True)
# PATH: antivirt L2 (phase2/k3k5/L2-tigertally/REPORT.md) -- bank.aplus' root probe does
# std::string(getenv("PATH")) + "/daemonsu" with no NULL check; without PATH it strlen()s NULL (K3 crash)
check("seed: PATH set and non-empty (L2: getenv(\"PATH\") must not be NULL or \"\")", bool(got.get("PATH")), True)
check("seed: the two system-server classpaths are empty, not NULL ([PARTIAL])",
      [got.get(n) for n in ("SYSTEMSERVERCLASSPATH", "STANDALONE_SYSTEMSERVER_JARS")], ["", ""])

# 2. zygote.cfg -- B′: no env block (the launcher builds the environment; OH init caps a value at 127 bytes and a cfg
# list would be a second copy of oh_zygote_env.h), init starts the launcher in its own domain
svc = CFG["services"][0]
check("cfg: no env block (B′)", "env" in svc, False)
check("cfg: secon is the launcher's domain", svc.get("secon"), "u:r:zygote_launcher:s0")
check("cfg: init execs the launcher with the bind option before the zygote's own arguments",
      svc.get("path"), ["/system/bin/zygote", "--oh-android-bind", "-Xzygote",
                        "/system/android/bin", "--zygote", "--nice-name=zygote"])
# the deployed copy (deploy_manifest: out/config/zygote-x/config/zygote.cfg -> /system/etc/init/zygote.cfg) is the
# source byte for byte (build_deploy_config.sh copies it; main keeps the two equal): a cfg change that is not in the
# tracked copy would deploy the old cfg
check("cfg: out/config/zygote-x/config/zygote.cfg == the source, byte for byte",
      (ROOT / "out/config/zygote-x/config/zygote.cfg").read_bytes() == (ROOT / "src/framework/zygote-x/config/zygote.cfg").read_bytes(), True)
boot = [c for j in CFG["jobs"] if j["name"] == "boot" for c in j["cmds"]]
check("cfg: boot job: mkdir /data/cache, then restorecon /data/cache, both before start zygote",
      ("mkdir /data/cache" in boot and "restorecon /data/cache" in boot
       and boot.index("mkdir /data/cache") < boot.index("restorecon /data/cache") < boot.index("start zygote")), True)
# OH init's DoMkDir applies mode / owner to an existing path as well, through a symlink (chmod / chown follow); its own
# restorecon tests a stale errno after a successful mkdir (Codex round 3).  Every command of every job that names the
# path -- normalised: "/data//cache", "/data/cache/.", "/data/./cache" are the same path -- must be one of the two lines
# above (Codex round 3: the scan covered one job and the exact spelling only)
import posixpath
def norm(a):
    return posixpath.normpath(re.sub(r"/+", "/", a)) if a.startswith("/") else a
ALLOWED = {("mkdir", "/data/cache"), ("restorecon", "/data/cache")}
touch = [(j["name"], c) for j in CFG["jobs"] for c in j["cmds"]
         if any(norm(a) == "/data/cache" or norm(a).startswith("/data/cache/") for a in c.split()[1:])]
# each of the two lines once, and both before "start zygote" (Codex round 4, optional hardening): the boot job is the
# only place, a repeat or a late copy is refused
boot_all = [c for j in CFG["jobs"] for c in j["cmds"]]
check("cfg: mkdir / restorecon of /data/cache each exactly once in all jobs",
      [boot_all.count("mkdir /data/cache"), boot_all.count("restorecon /data/cache")], [1, 1])
check("cfg: nothing names /data/cache after start zygote",
      [c for c in boot[boot.index("start zygote") + 1:] if "/data/cache" in c] if "start zygote" in boot else ["no start zygote"], [])
check("cfg: every job's command naming /data/cache (normalised) is the one-argument mkdir or the restorecon",
      [(j, c) for j, c in touch if (c.split()[0], " ".join(norm(a) for a in c.split()[1:])) not in ALLOWED
       or c not in ("mkdir /data/cache", "restorecon /data/cache")], [])
print("passed=%d failed=%d" % (passed, failed))
print("host_zygote_env_test: %s" % ("PASS" if failed == 0 else "FAIL"))
sys.exit(1 if failed else 0)
