#!/usr/bin/env python3
"""Host unit + behavioral + mutation test for Round r6g platform fixes:
  1. GraphicsStatsLogic + GraphicsStatsAdapter:
     - Allocates a single process-scoped 4 KiB SharedMemory region (GFXStats-<pid>)
       and returns a fresh ParcelFileDescriptor.dup(...) per requestBufferForProcess
       call, eliminating the HardwareRenderer.getFd() NullPointerException on 100%
       of HWUI apps without leaking FDs.
     - Preserves fail-closed caller package & non-null callback validation.
     - Gracefully falls back to null if SharedMemory creation fails.
  2. SettingsRingtoneCacheLogic + ContentProviderBridge.openFile() / getType():
     - Serves AOSP SettingsProvider's three default-sound cache URIs
       (content://[user@]settings/system/{alarm_alert_cache,ringtone_cache,
       notification_sound_cache}) read-only from real OHOS system audio files
       before connecting to OH DataShare (eliminating extSpCtl == nullptr and
       MediaPlayer FileNotFoundException / NullPointerException).
     - Fails closed with SecurityException on any write/append/truncate/null mode.
     - Rejects non-settings authorities and non-cache paths (leaves normal DataShare
       routing untouched) and throws honest FileNotFoundException when no backing
       file is readable.

Run:
  python3 tool/tests/host_r6g_graphicsstats_shm_and_ringtone_cache_test.py [--selftest-mutations]
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GS_LOGIC_REL = "src/framework/app-bridge/graphics/java/GraphicsStatsLogic.java"
GS_ADP_REL = "src/framework/app-bridge/graphics/java/GraphicsStatsAdapter.java"
RC_LOGIC_REL = "src/framework/app-bridge/contentprovider/java/SettingsRingtoneCacheLogic.java"
CPB_REL = "src/framework/app-bridge/contentprovider/java/ContentProviderBridge.java"

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq  # noqa: E402


def find_javac_java() -> tuple[str, str]:
    jdk = Path(hostreq.jdk_bin("host_r6g_graphicsstats_shm_and_ringtone_cache_test.py"))
    return str(jdk / "javac"), str(jdk / "java")


def extract_method(src: str, signature_prefix: str) -> str:
    idx = src.find(signature_prefix)
    if idx < 0:
        raise ValueError(f"signature not found: {signature_prefix}")
    brace = src.find("{", idx)
    if brace < 0:
        raise ValueError(f"no body for: {signature_prefix}")
    depth = 0
    in_str = in_chr = in_line = in_blk = False
    i = brace
    n = len(src)
    while i < n:
        c = src[i]
        nxt = src[i + 1] if i + 1 < n else ""
        if in_line:
            if c == "\n":
                in_line = False
        elif in_blk:
            if c == "*" and nxt == "/":
                in_blk = False
                i += 1
        elif in_str:
            if c == "\\":
                i += 1
            elif c == '"':
                in_str = False
        elif in_chr:
            if c == "\\":
                i += 1
            elif c == "'":
                in_chr = False
        else:
            if c == "/" and nxt == "/":
                in_line = True
                i += 1
            elif c == "/" and nxt == "*":
                in_blk = True
                i += 1
            elif c == '"':
                in_str = True
            elif c == "'":
                in_chr = True
            elif c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    return src[idx : i + 1]
        i += 1
    raise ValueError(f"unclosed braces for: {signature_prefix}")


def run_case(srcs: dict[str, str], javac: str, java: str) -> tuple[bool, str]:
    gs_req = extract_method(
        srcs["gs_adp"],
        "    public ParcelFileDescriptor requestBufferForProcess(String packageName,",
    )
    cpb_open = extract_method(
        srcs["cpb"],
        "    public ParcelFileDescriptor openFile(AttributionSource attributionSource,",
    )
    cpb_type = extract_method(
        srcs["cpb"],
        "    public String getType(AttributionSource attributionSource, Uri uri)",
    )

    files = {
        "adapter/graphics/GraphicsStatsLogic.java": srcs["gs_logic"],
        "adapter/contentprovider/SettingsRingtoneCacheLogic.java": srcs["rc_logic"],
        "adapter/core/AdapterLog.java": """
package adapter.core;
import java.util.*;
public final class AdapterLog {
    public static final List<String> PARTIALS = new ArrayList<>();
    public static void reset() { PARTIALS.clear(); }
    public static void d(String t, String m) {}
    public static void i(String t, String m) {}
    public static void w(String t, String m) {}
    public static void e(String t, String m) {}
    public static void partial(String t, String m) { PARTIALS.add(t + ":" + m); }
    public static SecurityException systemOnly(String t, String m) {
        return new SecurityException("systemOnly:" + t + ":" + m);
    }
}
""",
        "android/app/ActivityThread.java": """
package android.app;
public final class ActivityThread {
    public static String sPkg = "com.example.app";
    public static String currentPackageName() { return sPkg; }
}
""",
        "android/os/Process.java": """
package android.os;
public final class Process {
    public static int sPid = 4242;
    public static int myPid() { return sPid; }
}
""",
        "android/system/ErrnoException.java": """
package android.system;
public class ErrnoException extends Exception {
    public ErrnoException(String msg) { super(msg); }
}
""",
        "android/os/SharedMemory.java": """
package android.os;
import android.system.ErrnoException;
import java.io.FileDescriptor;
import java.util.concurrent.atomic.AtomicInteger;
public final class SharedMemory {
    public static final AtomicInteger CREATE_CALLS = new AtomicInteger(0);
    public static boolean FAIL_CREATE = false;
    public static String LAST_NAME = null;
    public static int LAST_SIZE = -1;
    private final FileDescriptor fd = new FileDescriptor();
    public static void reset() { CREATE_CALLS.set(0); FAIL_CREATE = false; LAST_NAME = null; LAST_SIZE = -1; }
    public static SharedMemory create(String name, int size) throws ErrnoException {
        CREATE_CALLS.incrementAndGet();
        LAST_NAME = name;
        LAST_SIZE = size;
        if (FAIL_CREATE) throw new ErrnoException("memfd unavailable");
        return new SharedMemory();
    }
    public FileDescriptor getFileDescriptor() { return fd; }
}
""",
        "android/os/ParcelFileDescriptor.java": """
package android.os;
import java.io.File;
import java.io.FileDescriptor;
import java.io.FileNotFoundException;
import java.io.IOException;
import java.util.concurrent.atomic.AtomicInteger;
public final class ParcelFileDescriptor {
    public static final int MODE_READ_ONLY = 0x10000000;
    public static final AtomicInteger DUP_CALLS = new AtomicInteger(0);
    public static final AtomicInteger OPEN_CALLS = new AtomicInteger(0);
    public static String LAST_OPEN_PATH = null;
    public static int LAST_OPEN_MODE = 0;
    public final int fdNum;
    private ParcelFileDescriptor(int n) { this.fdNum = n; }
    public static void reset() { DUP_CALLS.set(0); OPEN_CALLS.set(0); LAST_OPEN_PATH = null; LAST_OPEN_MODE = 0; }
    public static ParcelFileDescriptor dup(FileDescriptor fd) throws IOException {
        if (fd == null) throw new IOException("null fd");
        return new ParcelFileDescriptor(100 + DUP_CALLS.incrementAndGet());
    }
    public static ParcelFileDescriptor open(File f, int mode) throws FileNotFoundException {
        if (f == null || !f.isFile()) throw new FileNotFoundException("missing: " + f);
        OPEN_CALLS.incrementAndGet();
        LAST_OPEN_PATH = f.getPath();
        LAST_OPEN_MODE = mode;
        return new ParcelFileDescriptor(200 + OPEN_CALLS.get());
    }
    public static ParcelFileDescriptor adoptFd(int fd) { return new ParcelFileDescriptor(fd); }
    public int getFd() { return fdNum; }
}
""",
        "android/view/IGraphicsStatsCallback.java": """
package android.view;
public interface IGraphicsStatsCallback {}
""",
        "android/content/AttributionSource.java": """
package android.content;
public final class AttributionSource {}
""",
        "android/os/ICancellationSignal.java": """
package android.os;
public interface ICancellationSignal {}
""",
        "android/provider/Settings.java": """
package android.provider;
public final class Settings {
    public static final String AUTHORITY = "settings";
}
""",
        "android/net/Uri.java": """
package android.net;
import java.util.*;
public final class Uri {
    private final String authority;
    private final List<String> segments;
    private final String raw;
    public Uri(String authority, List<String> segments) {
        this.authority = authority;
        this.segments = segments;
        this.raw = "content://" + authority + "/" + String.join("/", segments);
    }
    public String getAuthority() { return authority; }
    public List<String> getPathSegments() { return segments; }
    @Override public String toString() { return raw; }
}
""",
        "adapter/contentprovider/ContentProviderUriConverter.java": """
package adapter.contentprovider;
import android.net.Uri;
public final class ContentProviderUriConverter {
    public static String toOhUri(Uri u) { return "datashare:///" + u; }
}
""",
        "adapter/graphics/GsAdapterProd.java": f"""
package adapter.graphics;
import adapter.core.AdapterLog;
import android.app.ActivityThread;
import android.os.ParcelFileDescriptor;
import android.os.Process;
import android.os.SharedMemory;
import android.system.ErrnoException;
import android.view.IGraphicsStatsCallback;
import java.io.IOException;
public final class GsAdapterProd {{
    private static final String TAG = "GraphicsStatsAdapter";
    private final Object mBufferLock = new Object();
    private SharedMemory mProcessBuffer;
    private volatile boolean mLoggedPartial;
{gs_req}
}}
""",
        "adapter/contentprovider/CpbProd.java": f"""
package adapter.contentprovider;
import adapter.core.AdapterLog;
import android.content.AttributionSource;
import android.net.Uri;
import android.os.ICancellationSignal;
import android.os.ParcelFileDescriptor;
import android.provider.Settings;
import java.io.FileNotFoundException;
public final class CpbProd {{
    private static final String TAG = "OH_CPBridge";
    public String mAuthority = Settings.AUTHORITY;
    public long mNativeHandle = 1L;
    public boolean connectOk = false;
    public int ensureConnectedCalls = 0;
    public int nativeOpenCalls = 0;
    public int nativeTypeCalls = 0;
    private boolean ensureConnected() {{ ensureConnectedCalls++; return connectOk; }}
    private int nativeOpenFile(long h, String u, String m) {{ nativeOpenCalls++; return 77; }}
    private String nativeGetType(long h, String u) {{ nativeTypeCalls++; return "text/plain"; }}
{cpb_type}
{cpb_open}
}}
""",
        "R6gTestRunner.java": """
import adapter.contentprovider.CpbProd;
import adapter.contentprovider.SettingsRingtoneCacheLogic;
import adapter.core.AdapterLog;
import adapter.graphics.GraphicsStatsLogic;
import adapter.graphics.GsAdapterProd;
import android.app.ActivityThread;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.os.Process;
import android.os.SharedMemory;
import android.view.IGraphicsStatsCallback;
import java.io.File;
import java.io.FileNotFoundException;
import java.util.*;

public final class R6gTestRunner {
    static void check(boolean cond, String msg) {
        if (!cond) throw new AssertionError("FAIL_R6G: " + msg);
    }

    interface Body { void run() throws Exception; }

    static void expectThrows(Class<? extends Throwable> cls, Body r, String msg) {
        try {
            r.run();
        } catch (Throwable t) {
            if (cls.isInstance(t)) return;
            throw new AssertionError("FAIL_R6G: " + msg + " threw wrong type " + t);
        }
        throw new AssertionError("FAIL_R6G: " + msg + " did not throw " + cls.getSimpleName());
    }

    public static void main(String[] args) throws Exception {
        // === PART 1: GraphicsStatsLogic & GraphicsStatsAdapter ===
        check(GraphicsStatsLogic.BUFFER_SIZE_BYTES >= 4096
                && (GraphicsStatsLogic.BUFFER_SIZE_BYTES % 4096) == 0,
                "buffer size must be >=4096 and page-aligned");
        check("GFXStats-4242".equals(GraphicsStatsLogic.bufferNameForPid(4242)), "bufferNameForPid");
        check("GFXStats-0".equals(GraphicsStatsLogic.bufferNameForPid(-5)), "bufferNameForPid clamp");

        SharedMemory.reset();
        ParcelFileDescriptor.reset();
        AdapterLog.reset();
        ActivityThread.sPkg = "com.example.app";
        Process.sPid = 4242;
        GsAdapterProd gs = new GsAdapterProd();
        IGraphicsStatsCallback cb = new IGraphicsStatsCallback() {};

        // Fail-closed caller validation preserved
        expectThrows(SecurityException.class, () -> gs.requestBufferForProcess("com.evil.app", cb),
                "foreign package rejected");
        expectThrows(IllegalArgumentException.class, () -> gs.requestBufferForProcess("com.example.app", null),
                "null callback rejected");
        check(SharedMemory.CREATE_CALLS.get() == 0, "rejected calls must not allocate SharedMemory");

        // Valid request allocates ONE process-local SharedMemory and returns fresh dup PFD each call
        ParcelFileDescriptor pfd1 = gs.requestBufferForProcess("com.example.app", cb);
        ParcelFileDescriptor pfd2 = gs.requestBufferForProcess("com.example.app", cb);
        check(pfd1 != null && pfd2 != null, "valid request must return non-null PFD");
        check(pfd1.getFd() != pfd2.getFd(), "each request must return fresh dup PFD (no double-close)");
        check(SharedMemory.CREATE_CALLS.get() == 1, "SharedMemory created once per process; got=" + SharedMemory.CREATE_CALLS.get());
        check("GFXStats-4242".equals(SharedMemory.LAST_NAME), "shm name=" + SharedMemory.LAST_NAME);
        check(SharedMemory.LAST_SIZE == GraphicsStatsLogic.BUFFER_SIZE_BYTES, "shm size=" + SharedMemory.LAST_SIZE);

        // Fallback when SharedMemory.create fails -> graceful null + partial log
        SharedMemory.reset();
        SharedMemory.FAIL_CREATE = true;
        AdapterLog.reset();
        GsAdapterProd gsFail = new GsAdapterProd();
        ParcelFileDescriptor pfdNull = gsFail.requestBufferForProcess("com.example.app", cb);
        check(pfdNull == null, "SharedMemory failure must return null gracefully");
        check(AdapterLog.PARTIALS.size() == 1, "SharedMemory failure must log partial once");

        // === PART 2: SettingsRingtoneCacheLogic ===
        check(SettingsRingtoneCacheLogic.isSettingsAuthority("settings"), "plain settings");
        check(SettingsRingtoneCacheLogic.isSettingsAuthority("200@settings"), "multi-user settings");
        check(SettingsRingtoneCacheLogic.isSettingsAuthority("0@settings"), "user 0 settings");
        check(!SettingsRingtoneCacheLogic.isSettingsAuthority("media"), "reject media");
        check(!SettingsRingtoneCacheLogic.isSettingsAuthority("@settings"), "reject empty user");
        check(!SettingsRingtoneCacheLogic.isSettingsAuthority("abc@settings"), "reject non-numeric user");
        check(!SettingsRingtoneCacheLogic.isSettingsAuthority("com.evil.settings"), "reject evil settings");
        check(!SettingsRingtoneCacheLogic.isSettingsAuthority(null), "reject null authority");

        check("alarm_alert_cache".equals(SettingsRingtoneCacheLogic.resolveCacheKey(List.of("system", "alarm_alert_cache"))), "alarm key");
        check("ringtone_cache".equals(SettingsRingtoneCacheLogic.resolveCacheKey(List.of("system", "ringtone_cache"))), "ringtone key");
        check("notification_sound_cache".equals(SettingsRingtoneCacheLogic.resolveCacheKey(List.of("system", "notification_sound_cache"))), "notif key");
        check(SettingsRingtoneCacheLogic.resolveCacheKey(List.of("global", "alarm_alert_cache")) == null, "reject global table");
        check(SettingsRingtoneCacheLogic.resolveCacheKey(List.of("system", "other_key")) == null, "reject non-cache key");
        check(SettingsRingtoneCacheLogic.resolveCacheKey(List.of("system", "alarm_alert_cache", "extra")) == null, "reject extra segment");
        check(SettingsRingtoneCacheLogic.resolveCacheKey(null) == null, "reject null segments");

        check(SettingsRingtoneCacheLogic.isReadOnlyMode("r"), "r allowed");
        for (String bad : new String[] { null, "", "w", "rw", "wa", "wt", "rwt", "R" }) {
            check(!SettingsRingtoneCacheLogic.isReadOnlyMode(bad), "write/invalid mode rejected: " + bad);
        }

        // Candidate selection prefers WAV first, falls back to OGG, returns null when none readable
        Set<String> both = Set.of("/system/etc/graphic/bootsound.wav", "/system/etc/capture.ogg");
        check("/system/etc/graphic/bootsound.wav".equals(
                SettingsRingtoneCacheLogic.selectBackingFile("alarm_alert_cache", both::contains)), "prefer WAV");
        Set<String> oggOnly = Set.of("/system/etc/arkui/timepicker.ogg");
        check("/system/etc/arkui/timepicker.ogg".equals(
                SettingsRingtoneCacheLogic.selectBackingFile("notification_sound_cache", oggOnly::contains)), "fallback OGG");
        check(SettingsRingtoneCacheLogic.selectBackingFile("ringtone_cache", p -> false) == null, "none readable -> null");
        check("audio/wav".equals(SettingsRingtoneCacheLogic.mimeTypeForPath("/system/etc/graphic/bootsound.wav")), "wav mime");
        check("audio/ogg".equals(SettingsRingtoneCacheLogic.mimeTypeForPath("/system/etc/capture.ogg")), "ogg mime");

        // === PART 3: ContentProviderBridge.openFile() / getType() real slice ===
        // On host Linux /system/etc/graphic/bootsound.wav does not exist, so test:
        // (a) Write mode on settings cache URI MUST throw SecurityException BEFORE ensureConnected()!
        CpbProd cpb = new CpbProd();
        Uri alarmUri = new Uri("200@settings", List.of("system", "alarm_alert_cache"));
        expectThrows(SecurityException.class, () -> cpb.openFile(null, alarmUri, "w", null),
                "write mode on alarm_alert_cache must fail closed with SecurityException");
        check(cpb.ensureConnectedCalls == 0, "settings cache must not connect to OH DataShare");

        // (b) Read mode when no OH audio file exists on host throws FileNotFoundException BEFORE ensureConnected()!
        expectThrows(FileNotFoundException.class, () -> cpb.openFile(null, alarmUri, "r", null),
                "read mode with missing files throws FNFE");
        check(cpb.ensureConnectedCalls == 0, "read mode cache miss must not hit OH DataShare");

        // (c) getType on settings cache URI does NOT connect to OH DataShare
        String t = cpb.getType(null, alarmUri);
        check(cpb.ensureConnectedCalls == 0 && cpb.nativeTypeCalls == 0, "getType cache skips OH DataShare; got=" + t);

        // (d) Non-cache settings URI still routes to OH DataShare cleanly
        cpb.connectOk = true;
        Uri otherUri = new Uri("settings", List.of("system", "other_blob"));
        ParcelFileDescriptor pfdOther = cpb.openFile(null, otherUri, "r", null);
        check(pfdOther != null && pfdOther.getFd() == 77 && cpb.nativeOpenCalls == 1,
                "non-cache URI must preserve OH DataShare route");

        // (e) Non-settings authority bridge must NOT intercept system/alarm_alert_cache
        CpbProd mediaBridge = new CpbProd();
        mediaBridge.mAuthority = "media";
        mediaBridge.connectOk = true;
        Uri mediaUri = new Uri("media", List.of("system", "alarm_alert_cache"));
        ParcelFileDescriptor pfdMedia = mediaBridge.openFile(null, mediaUri, "w", null);
        check(pfdMedia != null && pfdMedia.getFd() == 77 && mediaBridge.nativeOpenCalls == 1,
                "non-settings bridge must not hijack media openFile");

        System.out.println("PASS_R6G_ALL");
    }
}
""",
    }

    with tempfile.TemporaryDirectory(prefix="r6g-host-") as td:
        tdir = Path(td)
        paths = []
        for rel, content in files.items():
            p = tdir / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8")
            paths.append(str(p))
        c = subprocess.run([javac, "-d", str(tdir / "out"), *paths], capture_output=True, text=True)
        if c.returncode != 0:
            return False, f"javac failed:\n{c.stderr}"
        r = subprocess.run([java, "-cp", str(tdir / "out"), "R6gTestRunner"],
                           capture_output=True, text=True)
        if r.returncode != 0 or "PASS_R6G_ALL" not in r.stdout:
            return False, f"java failed rc={r.returncode}:\n{r.stdout}\n{r.stderr}"
        return True, r.stdout.strip()


MUTATIONS = [
    ("R6G-M01_gs_buffer_too_small", "gs_logic",
     "public static final int BUFFER_SIZE_BYTES = 4096;",
     "public static final int BUFFER_SIZE_BYTES = 256;"),
    ("R6G-M02_gs_drop_pid_clamp", "gs_logic",
     'return "GFXStats-" + Math.max(0, pid);',
     'return "GFXStats-" + pid;'),
    ("R6G-M03_gs_skip_validate_before_shm", "gs_adp",
     "GraphicsStatsLogic.validateRequest(packageName, ActivityThread.currentPackageName(),\n                callback != null);",
     "// mutant: skipped validateRequest"),
    ("R6G-M04_gs_return_null_like_r5x", "gs_adp",
     "return ParcelFileDescriptor.dup(mProcessBuffer.getFileDescriptor());",
     "ParcelFileDescriptor _m = ParcelFileDescriptor.dup(mProcessBuffer.getFileDescriptor()); return _m != null ? null : _m;"),
    ("R6G-M05_gs_recreate_shm_every_call", "gs_adp",
     "if (mProcessBuffer == null) {",
     "if (true) {"),
    ("R6G-M06_rc_accept_non_numeric_user_authority", "rc_logic",
     "if (c < '0' || c > '9') return false;",
     "if (false) return false;"),
    ("R6G-M07_rc_drop_alarm_cache_key", "rc_logic",
     "if (CACHE_ALARM.equals(key) || CACHE_RINGTONE.equals(key) || CACHE_NOTIFICATION.equals(key)) {",
     "if (CACHE_RINGTONE.equals(key) || CACHE_NOTIFICATION.equals(key)) {"),
    ("R6G-M08_rc_allow_global_table", "rc_logic",
     'if (!"system".equals(segments.get(0))) return null;',
     "if (false) return null;"),
    ("R6G-M09_rc_allow_write_mode", "rc_logic",
     'return "r".equals(mode);',
     'return mode != null && !mode.isEmpty();'),
    ("R6G-M10_cpb_drop_write_security_check", "cpb",
     "if (!SettingsRingtoneCacheLogic.isReadOnlyMode(mode)) {",
     "if (false) {"),
    ("R6G-M11_cpb_intercept_non_settings_bridge", "cpb",
     "if (Settings.AUTHORITY.equals(mAuthority) && uri != null\n                && SettingsRingtoneCacheLogic.isSettingsAuthority(uri.getAuthority())) {\n            String cacheKey = SettingsRingtoneCacheLogic.resolveCacheKey(uri.getPathSegments());\n            if (cacheKey != null) {\n                if (!SettingsRingtoneCacheLogic.isReadOnlyMode(mode)) {",
     "if (uri != null) {\n            String cacheKey = SettingsRingtoneCacheLogic.resolveCacheKey(uri.getPathSegments());\n            if (cacheKey != null) {\n                if (!SettingsRingtoneCacheLogic.isReadOnlyMode(mode)) {"),
    ("R6G-M12_cpb_getType_hits_datashare_for_cache", "cpb",
     "return path != null ? SettingsRingtoneCacheLogic.mimeTypeForPath(path) : null;",
     "if (path != null) return SettingsRingtoneCacheLogic.mimeTypeForPath(path);"),
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest-mutations", action="store_true")
    args = ap.parse_args()

    javac, java = find_javac_java()
    srcs = {
        "gs_logic": (ROOT / GS_LOGIC_REL).read_text(encoding="utf-8"),
        "gs_adp": (ROOT / GS_ADP_REL).read_text(encoding="utf-8"),
        "rc_logic": (ROOT / RC_LOGIC_REL).read_text(encoding="utf-8"),
        "cpb": (ROOT / CPB_REL).read_text(encoding="utf-8"),
    }
    ok, msg = run_case(srcs, javac, java)
    if not ok:
        print(f"[BASELINE FAIL] {msg}")
        return 1
    print(f"[BASELINE PASS] {msg}")

    if not args.selftest_mutations:
        return 0

    killed = 0
    for name, key, old, new in MUTATIONS:
        if old not in srcs[key]:
            print(f"[ANCHOR MISSING] {name} in {key}")
            return 1
        mut = dict(srcs)
        mut[key] = srcs[key].replace(old, new, 1)
        m_ok, m_msg = run_case(mut, javac, java)
        if m_ok:
            print(f"[MUTANT SURVIVED] {name}")
            return 1
        killed += 1
        last = m_msg.splitlines()[-1] if m_msg else ""
        print(f"[MUTANT KILLED] {name}: {last}")
    print(f"ALL PASS: baseline + {killed}/{len(MUTATIONS)} mutants killed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
