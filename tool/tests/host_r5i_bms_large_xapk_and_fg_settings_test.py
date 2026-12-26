#!/usr/bin/env python3
"""Host regression + mutation tests for r5i:

Part A (C++ Route A libbms.z.so — base_bundle_installer.cpp.patch):
  - Extracts real AdapterReadApk / AdapterWriteApk / snapshotLimit logic from
    base_bundle_installer.cpp.patch and executes it natively via g++:
    1. Small APKs (<= threshold) use read-only anonymous mmap.
    2. Large APKs (> threshold) stream into an immediately-unlinked private 0600
       file under HAP_COPY_PATH/STREAM_INSTALL_PATH and mmap(PROT_READ, MAP_PRIVATE)
       leaving 0 leftover files on disk, immutable bytes, and exact content parity
       through AdapterWriteApk.
    3. Remaining byte budget is enforced; pinnedIdentity stays capped at 512 MiB
       while non-pinned feature-split XAPKs allow >512 MiB up to UINT32_MAX.

Part B (Java Route B oh-adapter-framework.jar):
  - AppSchedulerBridge.wasFgNotifyWatchdogFlushedRecently -> AbilitySchedulerBridge
    switches to 500 ms OH_FG_WATCHDOG_FAST_DELAY_MS so stalled warm BG->FG beats
    OHOS AMS 2500 ms LIFECYCLE_HALF_TIMEOUT (1750 + 500 = 2250 ms < 2500 ms).
  - ActivityClientControllerAdapter suppresses stale BACKGROUND acks (both main
    reportBackgroundAckForToken and watchdog) once OH target state is FOREGROUND.
  - IntentWantConverter.applyExplicitTarget routes MANAGE_DEFAULT_APPS_SETTINGS
    (and sibling Android settings subpages) explicitly to com.ohos.settings /
    com.ohos.settings.MainAbility while preserving SETTINGS and
    APPLICATION_DETAILS_SETTINGS contracts.

Kills 10/10 targeted mutants (5 C++ + 5 Java).
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BMS_PATCH_REL = "src/ohos_patches/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp.patch"
ASB_REL = "src/framework/app-bridge/activity/java/AppSchedulerBridge.java"
ABSB_REL = "src/framework/app-bridge/activity/java/AbilitySchedulerBridge.java"
ACC_REL = "src/framework/app-bridge/activity/java/ActivityClientControllerAdapter.java"
IWC_REL = "src/framework/app-bridge/activity/java/IntentWantConverter.java"


def extract_patch_added_source(patch_text: str) -> str:
    out = []
    for ln in patch_text.splitlines():
        if ln.startswith("+++") or ln.startswith("---") or ln.startswith("@@"):
            continue
        if ln.startswith("+"):
            out.append(ln[1:])
        elif ln.startswith(" "):
            out.append(ln[1:])
    return "\n".join(out) + "\n"


def extract_slice(src: str, start_anchor: str, end_anchor: str) -> str:
    s = src.find(start_anchor)
    if s < 0:
        raise AssertionError(f"missing start anchor: {start_anchor!r}")
    e = src.find(end_anchor, s)
    if e < 0:
        raise AssertionError(f"missing end anchor: {end_anchor!r}")
    return src[s:e]


def extract_method(src: str, sig: str) -> str:
    s = src.find(sig)
    if s < 0:
        raise AssertionError(f"missing method signature: {sig!r}")
    brace = src.find("{", s)
    if brace < 0:
        raise AssertionError(f"missing '{{' after: {sig!r}")
    depth = 0
    i = brace
    in_str = False
    in_chr = False
    in_line = False
    in_block = False
    while i < len(src):
        ch = src[i]
        nxt = src[i + 1] if i + 1 < len(src) else ""
        if in_line:
            if ch == "\n":
                in_line = False
        elif in_block:
            if ch == "*" and nxt == "/":
                in_block = False
                i += 2
                continue
        elif in_str:
            if ch == "\\":
                i += 2
                continue
            if ch == '"':
                in_str = False
        elif in_chr:
            if ch == "\\":
                i += 2
                continue
            if ch == "'":
                in_chr = False
        else:
            if ch == "/" and nxt == "/":
                in_line = True
                i += 2
                continue
            if ch == "/" and nxt == "*":
                in_block = True
                i += 2
                continue
            if ch == '"':
                in_str = True
            elif ch == "'":
                in_chr = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return src[s : i + 1]
        i += 1
    raise AssertionError(f"unterminated method: {sig!r}")


def run_cpp_case(bms_patch_src: str) -> tuple[bool, str]:
    post = extract_patch_added_source(bms_patch_src)
    # Check production constants exist before scaling threshold for fast host run
    if "constexpr size_t maxAnonBytes = 32ULL * 1024 * 1024;" not in post:
        return False, "missing production maxAnonBytes = 32 MiB"
    if "constexpr size_t maxPinnedSnapshotBytes = 512ULL * 1024 * 1024;" not in post:
        return False, "missing production maxPinnedSnapshotBytes = 512 MiB"
    if "constexpr size_t maxSnapshotBytes = UINT32_MAX;" not in post:
        return False, "missing production maxSnapshotBytes = UINT32_MAX"
    if "memfd_create(" in post:
        return False, "forbidden memfd_create found in base_bundle_installer"

    read_fn = extract_method(post, "static bool AdapterReadApk(")
    write_fn = extract_method(post, "static bool AdapterWriteApk(")
    cap_block = extract_slice(
        post,
        "            constexpr size_t maxPinnedSnapshotBytes = 512ULL * 1024 * 1024;",
        "            const auto sha256 = protectedRequest ?",
    )
    # Scale threshold from 32 MiB -> 4096 B in host test so disk-backed path runs in <10 ms
    read_fn_scaled = read_fn.replace("32ULL * 1024 * 1024", "4096ULL")

    harness = f"""
#include <algorithm>
#include <atomic>
#include <cassert>
#include <cerrno>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <dirent.h>
#include <fcntl.h>
#include <filesystem>
#include <functional>
#include <iostream>
#include <string>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>
#include <vector>

namespace fs = std::filesystem;

struct ScopeGuard {{
    std::function<void()> fn;
    bool active = true;
    explicit ScopeGuard(std::function<void()> f) : fn(std::move(f)) {{}}
    ~ScopeGuard() {{ if (active && fn) fn(); }}
    void Dismiss() {{ active = false; }}
}};

struct AdapterApkReadView {{
    const char *path;
    const uint8_t *bytes;
    size_t size;
}};

namespace ServiceConstants {{
    static std::string HAP_COPY_PATH;
    constexpr char STREAM_INSTALL_PATH[] = "stream_install";
}}

namespace BundleUtil {{
    static int64_t GetCurrentTimeNs() {{
        static std::atomic<int64_t> t{{1000000}};
        return ++t;
    }}
}}

static int gAnonMmaps = 0;
static int gFileMmaps = 0;
static int gFileMmapReadOnly = 0;

static void *trackedMmap(void *addr, size_t len, int prot, int flags, int fd, off_t off) {{
    if ((flags & MAP_ANONYMOUS) != 0) {{
        ++gAnonMmaps;
    }} else if (fd >= 0) {{
        ++gFileMmaps;
        if (prot == PROT_READ && (flags & MAP_PRIVATE) != 0) {{
            ++gFileMmapReadOnly;
        }}
    }}
    return mmap(addr, len, prot, flags, fd, off);
}}

#define mmap trackedMmap
{read_fn_scaled}
#undef mmap

{write_fn}

static int checkBudget(bool pinnedIdentity, bool verifySignatures, size_t inputBytes) {{
    constexpr int ERR_APPEXECFWK_INSTALL_INTERNAL_ERROR = -99;
{cap_block}
    return 0;
}}

static void require(bool cond, const char *msg) {{
    if (!cond) {{
        std::cerr << "FAIL_CPP: " << msg << std::endl;
        std::exit(2);
    }}
}}

int main(int argc, char **argv) {{
    std::string tmpDir = argv[1];
    ServiceConstants::HAP_COPY_PATH = tmpDir;
    std::string streamDir = tmpDir + "/stream_install";
    fs::create_directories(streamDir);

    // 1. Small APK (<= 4096 B) uses anonymous mmap
    std::string smallPath = tmpDir + "/small.apk";
    {{
        int fd = open(smallPath.c_str(), O_RDWR | O_CREAT | O_TRUNC, 0600);
        require(fd >= 0, "create small");
        std::vector<uint8_t> data(1024, 0x5A);
        require(write(fd, data.data(), data.size()) == 1024, "write small");
        size_t rem = 100000;
        AdapterApkReadView v{{}};
        require(AdapterReadApk(smallPath, fd, rem, v), "read small ok");
        require(gAnonMmaps == 1 && gFileMmaps == 0, "small uses anon mmap");
        require(v.size == 1024 && v.bytes[0] == 0x5A && v.bytes[1023] == 0x5A, "small bytes match");
        require(rem == 100000 - 1024, "small decrements remaining");
        munmap(const_cast<uint8_t *>(v.bytes), v.size);
        close(fd);
    }}

    // 2. Large APK (> 4096 B) uses immediately-unlinked file-backed PROT_READ MAP_PRIVATE mmap
    std::string largePath = tmpDir + "/large.apk";
    const size_t largeSz = 128 * 1024 + 37;
    std::vector<uint8_t> expected(largeSz);
    for (size_t i = 0; i < largeSz; ++i) expected[i] = static_cast<uint8_t>((i * 131 + 17) & 0xFF);
    {{
        int fd = open(largePath.c_str(), O_RDWR | O_CREAT | O_TRUNC, 0600);
        require(fd >= 0, "create large");
        require(write(fd, expected.data(), expected.size()) == static_cast<ssize_t>(largeSz), "write large");
        size_t rem = 512 * 1024;
        AdapterApkReadView v{{}};
        require(AdapterReadApk(largePath, fd, rem, v), "read large ok");
        require(gFileMmaps == 1 && gFileMmapReadOnly == 1, "large uses read-only private file mmap");
        require(gAnonMmaps == 1, "large uses 0 anonymous mmap");
        // Verify stream_install directory has ZERO leftover snapshot files immediately!
        int entries = 0;
        for (const auto &e : fs::directory_iterator(streamDir)) {{ (void)e; ++entries; }}
        require(entries == 0, "unlinked snapshot leaves 0 files in stream_install");
        // Mutate source file AFTER AdapterReadApk — view MUST remain immutable!
        uint8_t poison = 0x00;
        require(pwrite(fd, &poison, 1, 0) == 1, "mutate source");
        require(v.size == largeSz && std::memcmp(v.bytes, expected.data(), largeSz) == 0, "large view immutable & exact");
        require(rem == 512 * 1024 - largeSz, "large decrements remaining");
        // AdapterWriteApk writes exact authenticated bytes out
        std::string outPath = tmpDir + "/deployed.apk";
        require(AdapterWriteApk(v, outPath), "AdapterWriteApk ok");
        std::vector<uint8_t> deployed(largeSz);
        int outFd = open(outPath.c_str(), O_RDONLY);
        require(outFd >= 0 && read(outFd, deployed.data(), largeSz) == static_cast<ssize_t>(largeSz), "read deployed");
        close(outFd);
        require(deployed == expected, "deployed bytes match authenticated snapshot");
        munmap(const_cast<uint8_t *>(v.bytes), v.size);
        close(fd);
    }}

    // 3. Budget enforcement: remaining < size MUST fail
    {{
        int fd = open(largePath.c_str(), O_RDONLY);
        size_t tiny = 1024;
        AdapterApkReadView v{{}};
        require(!AdapterReadApk(largePath, fd, tiny, v), "over-budget rejected");
        close(fd);
    }}

    // 4. Snapshot cap: pinnedIdentity stays capped at 512 MiB, feature-split allows 756 MiB & rejects >UINT32_MAX
    require(checkBudget(true, true, 512ULL * 1024 * 1024) == 0, "pinned 512 MiB allowed");
    require(checkBudget(true, true, 512ULL * 1024 * 1024 + 1) != 0, "pinned >512 MiB rejected");
    require(checkBudget(false, true, 756ULL * 1024 * 1024) == 0, "feature split 756 MiB allowed");
    require(checkBudget(false, true, 1300ULL * 1024 * 1024) == 0, "feature split 1.3 GiB allowed");
    require(checkBudget(false, true, static_cast<size_t>(UINT32_MAX) + 1ULL) != 0, "feature split >4 GiB rejected");

    std::cout << "PASS_CPP_R5I" << std::endl;
    return 0;
}}
"""
    with tempfile.TemporaryDirectory(prefix="r5i-cpp-") as td:
        tdir = Path(td)
        cpp = tdir / "test_r5i.cpp"
        exe = tdir / "test_r5i"
        cpp.write_text(harness, encoding="utf-8")
        c = subprocess.run(["g++", "-std=c++17", "-O2", str(cpp), "-o", str(exe)], capture_output=True, text=True)
        if c.returncode != 0:
            return False, f"g++ failed:\n{c.stderr}"
        r = subprocess.run([str(exe), str(tdir / "work")], capture_output=True, text=True, timeout=20)
        out = (r.stdout + r.stderr).strip()
        return (r.returncode == 0 and "PASS_CPP_R5I" in out), out


def run_java_case(asb_src: str, absb_src: str, acc_src: str, iwc_src: str) -> tuple[bool, str]:
    if "static final long OH_FG_WATCHDOG_FAST_DELAY_MS = 500L;" not in absb_src:
        return False, "missing production OH_FG_WATCHDOG_FAST_DELAY_MS = 500L"

    asb_block = extract_slice(
        asb_src,
        "    private static final java.util.concurrent.atomic.AtomicInteger sPendingForegroundRecordId =",
        "    public static void endSessionInfoWait()",
    )
    asb_block = asb_block.replace("OH_LOAD_WATCHDOG_DELAY_MS = 2500L;", "OH_LOAD_WATCHDOG_DELAY_MS = 100L;")
    asb_block = asb_block.replace("HEAVY_BIND_FG_FLUSH_DELAY_MS = 50L;", "HEAVY_BIND_FG_FLUSH_DELAY_MS = 10L;")
    asb_block = asb_block.replace("FG_NOTIFY_WATCHDOG_DELAY_MS = 1750L;", "FG_NOTIFY_WATCHDOG_DELAY_MS = 60L;")

    acc_block = extract_slice(
        acc_src,
        "    static final int OH_STATE_FOREGROUND   = 9;",
        "    // G2.14ah reportOnCreateDone",
    ).replace(
        "private static native int nativeAbilityTransitionDone(long ohTokenAddr, int ohState);",
        "static int nativeAbilityTransitionDone(long ohTokenAddr, int ohState) {\n"
        "        TRANSITIONS.add(Long.toHexString(ohTokenAddr) + \":\" + ohState);\n"
        "        return 0;\n"
        "    }",
    )
    acc_bg = extract_method(acc_src, "    static void reportBackgroundAckForToken(")

    absb_block = extract_slice(
        absb_src,
        "    private static final long OH_FG_WATCHDOG_DELAY_MS = 1800L;",
        "        // 2026-05-25 1D: client-side mission population removed.",
    )
    iwc_explicit = extract_method(iwc_src, "    private static void applyExplicitTarget(")
    iwc_explicit = iwc_explicit.replace("private static void applyExplicitTarget(", "public static void applyExplicitTarget(")

    files = {
        "adapter/core/AdapterLog.java": """
package adapter.core;
public final class AdapterLog {
    public static void i(String t, String m) {}
    public static void w(String t, String m) {}
    public static void d(String t, String m) {}
    public static void e(String t, String m) {}
    public static void e(String t, String m, Throwable e) {}
}
""",
        "adapter/core/OhTokenRegistry.java": """
package adapter.core;
import android.os.IBinder;
import java.util.concurrent.*;
public final class OhTokenRegistry {
    public static final ConcurrentHashMap<IBinder, Long> OH = new ConcurrentHashMap<>();
    public static Long findOhToken(IBinder tok) { return OH.get(tok); }
    public static boolean isLaunchFailed(long addr) { return false; }
}
""",
        "android/os/IBinder.java": "package android.os; public class IBinder {}",
        "android/os/Looper.java": """
package android.os;
public final class Looper {
    private static final Looper MAIN = new Looper();
    public static Looper getMainLooper() { return MAIN; }
}
""",
        "android/os/Handler.java": """
package android.os;
import java.util.*;
public class Handler {
    public static volatile boolean stallMain = false;
    public static final List<Runnable> queued = Collections.synchronizedList(new ArrayList<>());
    public Handler(Looper l) {}
    public boolean post(Runnable r) {
        if (stallMain) { queued.add(r); return true; }
        r.run(); return true;
    }
    public static void drain() {
        List<Runnable> copy = new ArrayList<>(queued);
        queued.clear();
        for (Runnable r : copy) r.run();
    }
}
""",
        "android/net/Uri.java": """
package android.net;
public final class Uri {
    private final String raw;
    public Uri(String raw) { this.raw = raw; }
    public String getScheme() {
        int i = raw.indexOf(':');
        return i > 0 ? raw.substring(0, i) : null;
    }
    public String getSchemeSpecificPart() {
        int i = raw.indexOf(':');
        return i > 0 ? raw.substring(i + 1) : raw;
    }
    @Override public String toString() { return raw; }
}
""",
        "android/content/Intent.java": """
package android.content;
import android.net.Uri;
public class Intent {
    public static final String ACTION_VIEW = "android.intent.action.VIEW";
    public static final String ACTION_OPEN_DOCUMENT = "android.intent.action.OPEN_DOCUMENT";
    public static final String ACTION_CREATE_DOCUMENT = "android.intent.action.CREATE_DOCUMENT";
    private String action;
    private String pkg;
    private Uri data;
    public Intent(String action) { this.action = action; }
    public Intent(String action, Uri data) { this.action = action; this.data = data; }
    public String getAction() { return action; }
    public String getPackage() { return pkg; }
    public Uri getData() { return data; }
}
""",
        "adapter/activity/AdapterTaskManager.java": """
package adapter.activity;
import android.os.IBinder;
public final class AdapterTaskManager {
    private static final AdapterTaskManager INST = new AdapterTaskManager();
    public static AdapterTaskManager getInstance() { return INST; }
    public boolean isInProcess(IBinder tok) { return false; }
}
""",
        "adapter/activity/AppSchedulerBridge.java": (
            "package adapter.activity;\n"
            "import adapter.core.AdapterLog;\n"
            "import android.os.Handler;\n"
            "import android.os.Looper;\n"
            "import java.util.concurrent.*;\n"
            "public final class AppSchedulerBridge {\n"
            '    static final String TAG = "AsbR5i";\n'
            "    public static final CopyOnWriteArrayList<Integer> fgFlushed = new CopyOnWriteArrayList<>();\n"
            "    static void reset() {\n"
            "        fgFlushed.clear(); cancelFgNotifyWatchdog(); sFgNotifyWatchdogFlushedAtNs.set(0L);\n"
            "        sHeavyBindActive.set(0); sSessionInfoWaiters.set(0);\n"
            "        sPendingForegroundRecordId.set(Integer.MIN_VALUE);\n"
            "    }\n"
            "    private static void nativeAttachAbilityThread(long tok) {}\n"
            "    private static void probeLog(String s) {}\n"
            "    private static void nativeNotifyApplicationForegrounded(int recId) { fgFlushed.add(recId); }\n"
            + asb_block
            + "\n}\n"
        ),
        "adapter/activity/ActivityClientControllerAdapter.java": (
            "package adapter.activity;\n"
            "import adapter.core.AdapterLog;\n"
            "import android.os.IBinder;\n"
            "import java.util.concurrent.*;\n"
            "public final class ActivityClientControllerAdapter {\n"
            '    static final String TAG = "AccR5i";\n'
            "    public static final CopyOnWriteArrayList<String> TRANSITIONS = new CopyOnWriteArrayList<>();\n"
            "    public static void reset() {\n"
            "        TRANSITIONS.clear(); sFgAckedCycle.clear(); sBgAckedCycle.clear(); sLatestOhTargetState.clear();\n"
            "    }\n"
            + acc_block
            + "\n"
            + acc_bg
            + "\n}\n"
        ),
        "adapter/activity/AbilitySchedulerBridge.java": (
            "package adapter.activity;\n"
            "public final class AbilitySchedulerBridge {\n"
            "    static final int OH_ABILITY_STATE_INITIAL = 0;\n"
            "    static final int OH_ABILITY_STATE_FOREGROUND_NEW = 5;\n"
            "    static final int OH_ABILITY_STATE_BACKGROUND_NEW = 6;\n"
            "    private static String mapLifecycleStateToItem(int s) { return \"S\" + s; }\n"
            "    private void logBridged(String a, String b) {}\n"
            "    public static void reset() {\n"
            "        sFgWatchdogs.values().forEach(f -> f.cancel(false)); sFgWatchdogs.clear();\n"
            "        sBgWatchdogs.values().forEach(f -> f.cancel(false)); sBgWatchdogs.clear();\n"
            "    }\n"
            + absb_block
            + "\n    }\n}\n"
        ),
        "adapter/activity/IwcR5iProd.java": (
            "package adapter.activity;\n"
            "import adapter.core.AdapterLog;\n"
            "import android.content.Intent;\n"
            "import android.net.Uri;\n"
            "public final class IwcR5iProd {\n"
            '    static final String TAG = "IwcR5i";\n'
            '    static final String OH_SETTINGS_BUNDLE = "com.ohos.settings";\n'
            '    static final String OH_SETTINGS_APP_INFO_URI = "application_info_entry";\n'
            "    static String mapPackageToBundleName(String p) { return p; }\n"
            "    public static final class WantParams {\n"
            "        public String bundleName, abilityName, action, uri;\n"
            "        public String[] ohParams;\n"
            "    }\n"
            + iwc_explicit
            + "\n}\n"
        ),
        "adapter/activity/DriverR5i.java": """
package adapter.activity;
import adapter.core.OhTokenRegistry;
import android.content.Intent;
import android.net.Uri;
import android.os.Handler;
import android.os.IBinder;

public final class DriverR5i {
    private static void check(boolean cond, String msg) {
        if (!cond) throw new AssertionError("FAIL_JAVA: " + msg);
    }

    public static void main(String[] args) throws Exception {
        // 1. Normal (unstalled) main looper -> FG watchdog uses standard 1800ms delay
        AppSchedulerBridge.reset();
        Handler.stallMain = false;
        AppSchedulerBridge.notifyForegroundDeferred(101);
        check(AppSchedulerBridge.fgFlushed.equals(java.util.List.of(101)), "normal-fg-flushed");
        check(!AppSchedulerBridge.wasFgNotifyWatchdogFlushedRecently(1500L), "normal-not-watchdog-flushed");
        check(AbilitySchedulerBridge.computeFgWatchdogDelayMs() == 1800L, "normal-fg-watchdog-1800ms");

        // 2. Stalled main looper -> fg-notify watchdog fires -> AbilitySchedulerBridge uses 500ms fast delay!
        AppSchedulerBridge.reset();
        Handler.stallMain = true;
        Handler.queued.clear();
        AppSchedulerBridge.notifyForegroundDeferred(202);
        Thread.sleep(160);
        check(AppSchedulerBridge.fgFlushed.equals(java.util.List.of(202)), "stalled-fg-watchdog-flushed");
        check(AppSchedulerBridge.wasFgNotifyWatchdogFlushedRecently(1500L), "stalled-flag-set-recently");
        check(AbilitySchedulerBridge.computeFgWatchdogDelayMs() == 500L, "stalled-fg-watchdog-500ms");

        // 3. Stale BACKGROUND ack (both main-thread and watchdog) MUST be dropped once target=FOREGROUND
        AbilitySchedulerBridge.reset();
        ActivityClientControllerAdapter.reset();
        OhTokenRegistry.OH.clear();
        IBinder tok = new IBinder();
        long oh = 0x5555L;
        OhTokenRegistry.OH.put(tok, oh);
        AbilitySchedulerBridge bridge = new AbilitySchedulerBridge();
        bridge.onScheduleAbilityTransaction(oh, null, AbilitySchedulerBridge.OH_ABILITY_STATE_BACKGROUND_NEW, false, 1, "pkg");
        bridge.onScheduleAbilityTransaction(oh, null, AbilitySchedulerBridge.OH_ABILITY_STATE_FOREGROUND_NEW, false, 1, "pkg");
        // Late main-thread BG ack arrives while target is FOREGROUND -> MUST BE SUPPRESSED!
        ActivityClientControllerAdapter.reportBackgroundAckForToken(tok);
        ActivityClientControllerAdapter.ackOhBackgroundFromWatchdog(oh);
        check(ActivityClientControllerAdapter.TRANSITIONS.isEmpty(),
                "stale-bg-suppressed-during-fg got=" + ActivityClientControllerAdapter.TRANSITIONS);
        // Transition back to BACKGROUND -> BG ack is allowed again!
        bridge.onScheduleAbilityTransaction(oh, null, AbilitySchedulerBridge.OH_ABILITY_STATE_BACKGROUND_NEW, false, 1, "pkg");
        ActivityClientControllerAdapter.reportBackgroundAckForToken(tok);
        check(ActivityClientControllerAdapter.TRANSITIONS.equals(java.util.List.of("5555:10")),
                "valid-bg-ack-allowed got=" + ActivityClientControllerAdapter.TRANSITIONS);
        AbilitySchedulerBridge.reset();

        // 4. IntentWantConverter routes MANAGE_DEFAULT_APPS_SETTINGS to com.ohos.settings/MainAbility
        for (String act : new String[] {
                "android.settings.MANAGE_DEFAULT_APPS_SETTINGS",
                "android.settings.MANAGE_APPLICATIONS_SETTINGS",
                "android.settings.APP_NOTIFICATION_SETTINGS",
                "android.settings.ACTION_MANAGE_OVERLAY_PERMISSION"}) {
            IwcR5iProd.WantParams wp = new IwcR5iProd.WantParams();
            wp.action = "some.old.action";
            IwcR5iProd.applyExplicitTarget(new Intent(act), wp);
            check("com.ohos.settings".equals(wp.bundleName)
                    && "com.ohos.settings.MainAbility".equals(wp.abilityName)
                    && wp.action == null, "settings-explicit-" + act);
        }
        // APPLICATION_DETAILS_SETTINGS contract preserved
        IwcR5iProd.WantParams wpDetails = new IwcR5iProd.WantParams();
        IwcR5iProd.applyExplicitTarget(
                new Intent("android.settings.APPLICATION_DETAILS_SETTINGS", new Uri("package:com.example.app")),
                wpDetails);
        check("application_info_entry".equals(wpDetails.uri), "app-details-preserved");

        System.out.println("PASS_JAVA_R5I");
    }
}
""",
    }
    with tempfile.TemporaryDirectory(prefix="r5i-java-") as td:
        tdir = Path(td)
        paths = []
        for rel, content in files.items():
            p = tdir / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8")
            paths.append(str(p))
        c = subprocess.run(["javac", "--release", "17", "-d", str(tdir), *paths], capture_output=True, text=True)
        if c.returncode != 0:
            return False, f"javac failed:\n{c.stderr}"
        r = subprocess.run(["java", "-cp", str(tdir), "adapter.activity.DriverR5i"], capture_output=True, text=True, timeout=20)
        out = (r.stdout + r.stderr).strip()
        return (r.returncode == 0 and "PASS_JAVA_R5I" in out), out


CPP_MUTANTS = [
    ("R5I-M1_bms_drops_unlink",
     "+    if (unlink(snapPath.c_str()) != 0) {",
     "+    if (false) {"),
    ("R5I-M2_bms_keeps_512m_cap_for_feature_splits",
     "+            const size_t snapshotLimit = pinnedIdentity ? maxPinnedSnapshotBytes : maxSnapshotBytes;",
     "+            const size_t snapshotLimit = maxPinnedSnapshotBytes;"),
    ("R5I-M3_bms_lifts_512m_cap_for_pinned_gms",
     "+            const size_t snapshotLimit = pinnedIdentity ? maxPinnedSnapshotBytes : maxSnapshotBytes;",
     "+            const size_t snapshotLimit = maxSnapshotBytes;"),
    ("R5I-M4_bms_uses_anon_mmap_for_large_apk",
     "+    if (size <= maxAnonBytes) {",
     "+    if (true) {"),
    ("R5I-M5_bms_skips_remaining_budget_decrement",
     "+    view = {path.c_str(), static_cast<const uint8_t *>(buffer), size};\n+    remaining -= size;\n+    return true;\n+}",
     "+    view = {path.c_str(), static_cast<const uint8_t *>(buffer), size};\n+    return true;\n+}"),
]

JAVA_MUTANTS = [
    ("R5I-M6_asb_skips_fg_watchdog_timestamp", ASB_REL,
     "sFgNotifyWatchdogFlushedAtNs.set(System.nanoTime());",
     "// mutant: skipped timestamp"),
    ("R5I-M7_absb_ignores_fast_fg_delay", ABSB_REL,
     "return AppSchedulerBridge.wasFgNotifyWatchdogFlushedRecently(1500L)\n                ? OH_FG_WATCHDOG_FAST_DELAY_MS\n                : OH_FG_WATCHDOG_DELAY_MS;",
     "return OH_FG_WATCHDOG_DELAY_MS;"),
    ("R5I-M8_acc_allows_stale_main_bg_during_fg", ACC_REL,
     "            if (isOhTargetForeground(ohAddr)) {\n                AdapterLog.i(TAG, \"reportBackgroundAckForToken: skipped stale BACKGROUND while target=FOREGROUND token=0x\"\n                        + Long.toHexString(ohAddr));\n                return;\n            }",
     "            // mutant: allow stale BG"),
    ("R5I-M9_acc_allows_stale_watchdog_bg_during_fg", ACC_REL,
     "        if (isOhTargetForeground(ohTokenAddr)) return;",
     "        // mutant: allow stale watchdog BG"),
    ("R5I-M10_iwc_drops_manage_default_apps", IWC_REL,
     '        } else if ("android.settings.MANAGE_DEFAULT_APPS_SETTINGS".equals(a)',
     '        } else if ("android.settings.NO_SUCH_ACTION".equals(a)'),
]


def main() -> int:
    bms_src = (ROOT / BMS_PATCH_REL).read_text(encoding="utf-8")
    java_srcs = {rel: (ROOT / rel).read_text(encoding="utf-8") for rel in (ASB_REL, ABSB_REL, ACC_REL, IWC_REL)}

    ok_cpp, out_cpp = run_cpp_case(bms_src)
    if not ok_cpp:
        print(f"[BASELINE CPP FAIL]\n{out_cpp}", file=sys.stderr)
        return 1
    print(f"[BASELINE CPP] PASS ({out_cpp})")

    ok_java, out_java = run_java_case(java_srcs[ASB_REL], java_srcs[ABSB_REL], java_srcs[ACC_REL], java_srcs[IWC_REL])
    if not ok_java:
        print(f"[BASELINE JAVA FAIL]\n{out_java}", file=sys.stderr)
        return 1
    print(f"[BASELINE JAVA] PASS ({out_java})")

    killed = 0
    total = len(CPP_MUTANTS) + len(JAVA_MUTANTS)

    for name, old, new in CPP_MUTANTS:
        assert bms_src.count(old) == 1, f"{name}: anchor count={bms_src.count(old)}"
        ok, out = run_cpp_case(bms_src.replace(old, new, 1))
        if ok:
            print(f"[MUTANT SURVIVED] {name}", file=sys.stderr)
            return 1
        killed += 1
        print(f"[MUTANT KILLED] {name}: {out.splitlines()[0] if out else 'failed'}")

    for name, rel, old, new in JAVA_MUTANTS:
        assert java_srcs[rel].count(old) == 1, f"{name}: anchor count={java_srcs[rel].count(old)}"
        mut = dict(java_srcs)
        mut[rel] = mut[rel].replace(old, new, 1)
        ok, out = run_java_case(mut[ASB_REL], mut[ABSB_REL], mut[ACC_REL], mut[IWC_REL])
        if ok:
            print(f"[MUTANT SURVIVED] {name}", file=sys.stderr)
            return 1
        killed += 1
        print(f"[MUTANT KILLED] {name}: {out.splitlines()[0] if out else 'failed'}")

    print(f"ALL PASS: baseline (C++ + Java) + {killed}/{total} mutants killed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
