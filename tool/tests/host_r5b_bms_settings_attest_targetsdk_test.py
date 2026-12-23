#!/usr/bin/env python3
# host-suite: linux-safe
"""Host + mutation tests for r5b:
  1. Authoritative OHOS BMS 'settings' authority absence attestation
     (GmsProviderDirectory, PackageManagerAdapter, oh_bundle_mgr_client,
      oh_adapter_install_apk_c_entry, bundle_mgr_host_impl.settings-attest.cpp.patch).
  2. Kernel-verified pre-bind own ApplicationInfo/targetSdkVersion bootstrap
     in AndroidPackageResolver.getApplicationInfo(pkgName, flags).
"""
import argparse
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq

ROOT = Path(__file__).resolve().parents[2]
GPD = "src/framework/app-bridge/package-manager/java/GmsProviderDirectory.java"
PM = "src/framework/app-bridge/package-manager/java/PackageManagerAdapter.java"
APR = "src/framework/app-bridge/package-manager/java/AndroidPackageResolver.java"
ENTRY_CPP = "src/framework/app-bridge/package-manager/jni/oh_adapter_install_apk_c_entry.cpp"
ARSC_CPP = "src/framework/app-bridge/package-manager/jni/arsc_resolver.cpp"
AXML_CPP = "src/framework/app-bridge/package-manager/jni/axml_parser.cpp"
BMS_CLI = "src/framework/app-bridge/package-manager/jni/oh_bundle_mgr_client.cpp"
BMS_PATCH = (
    "src/ohos_patches/foundation/bundlemanager/bundle_framework/"
    "services/bundlemgr/src/bundle_mgr_host_impl.settings-attest.cpp.patch"
)


def extract_method(src: str, signature: str) -> str:
    idx = src.index(signature)
    brace = src.index("{", idx)
    depth = 0
    for i in range(brace, len(src)):
        c = src[i]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return src[idx : i + 1]
    raise AssertionError(f"unbalanced braces for {signature}")


def build_axml(elements: list[tuple[str, list[tuple[str, int, int, str | int]]]]) -> bytes:
    """Build a minimal valid Android Binary XML (AXML) buffer for testing AxmlParser."""
    # Gather unique strings: element names, attr names, string attr values, "android" namespace
    strings: list[str] = []

    def add_str(s: str) -> int:
        if s not in strings:
            strings.append(s)
        return strings.index(s)

    # First reserve attribute names that carry a resource ID so resource map aligns 1:1
    res_map: list[int] = []
    attr_res_ids: dict[str, int] = {}
    for _, attrs in elements:
        for aname, res_id, _, _ in attrs:
            if res_id != 0 and aname not in attr_res_ids:
                add_str(aname)
                attr_res_ids[aname] = res_id
                res_map.append(res_id)

    ns_idx = add_str("http://schemas.android.com/apk/res/android")
    for ename, attrs in elements:
        if ename.startswith("/"):
            add_str(ename[1:])
        else:
            add_str(ename)
            for aname, _, dtype, val in attrs:
                add_str(aname)
                if dtype == 0x03 and isinstance(val, str):
                    add_str(val)

    # Encode UTF-8 string pool
    encoded = []
    offsets = []
    pos = 0
    for s in strings:
        raw = s.encode("utf-8")
        offsets.append(pos)
        entry = bytes([len(s), len(raw)]) + raw + b"\x00"
        encoded.append(entry)
        pos += len(entry)
    str_blob = b"".join(encoded)
    while len(str_blob) % 4 != 0:
        str_blob += b"\x00"

    sp_header_size = 28
    strings_start = sp_header_size + 4 * len(strings)
    sp_size = strings_start + len(str_blob)
    # UTF8_FLAG = 1 << 8 = 0x100
    sp_chunk = struct.pack(
        "<HHIIIIII",
        0x0001,
        sp_header_size,
        sp_size,
        len(strings),
        0,
        0x100,
        strings_start,
        0,
    )
    sp_chunk += b"".join(struct.pack("<I", o) for o in offsets) + str_blob

    rm_size = 8 + 4 * len(res_map)
    rm_chunk = struct.pack("<HHI", 0x0180, 8, rm_size) + b"".join(
        struct.pack("<I", r) for r in res_map
    )

    body = bytearray()
    for ename, attrs in elements:
        if ename.startswith("/"):
            name_i = strings.index(ename[1:])
            body += struct.pack("<HHIIIII", 0x0103, 16, 24, 1, 0xFFFFFFFF, 0xFFFFFFFF, name_i)
        else:
            name_i = strings.index(ename)
            chunk_size = 36 + 20 * len(attrs)
            body += struct.pack(
                "<HHIIIIIHHHHHH",
                0x0102,
                16,
                chunk_size,
                1,
                0xFFFFFFFF,
                0xFFFFFFFF,
                name_i,
                20,
                20,
                len(attrs),
                0,
                0,
                0,
            )
            for aname, res_id, dtype, val in attrs:
                ai = strings.index(aname)
                a_ns = ns_idx if res_id != 0 else 0xFFFFFFFF
                if dtype == 0x03 and isinstance(val, str):
                    vi = strings.index(val)
                    body += struct.pack("<IIIHBBi", a_ns, ai, vi, 8, 0, dtype, vi)
                else:
                    body += struct.pack("<IIIHBBI", a_ns, ai, 0xFFFFFFFF, 8, 0, dtype, int(val))

    total = 8 + len(sp_chunk) + len(rm_chunk) + len(body)
    return struct.pack("<HHI", 0x0003, 8, total) + sp_chunk + rm_chunk + bytes(body)


def build_arsc(type_configs: list[tuple[int, int, str, str, list[tuple[int, int, str | int]]]]) -> bytes:
    """Build a minimal valid resources.arsc ResTable with multiple ResTable_type config variants.
    Each entry in type_configs is (pkg_id, type_id, lang2, country2, [(entry_idx, vtype, val), ...]).
    """
    strings: list[str] = []

    def add_str(s: str) -> int:
        if s not in strings:
            strings.append(s)
        return strings.index(s)

    for _, _, _, _, entries in type_configs:
        for _, vtype, val in entries:
            if vtype == 0x03 and isinstance(val, str):
                add_str(val)

    def make_str_pool(items: list[str]) -> bytes:
        enc = []
        offs = []
        pos = 0
        for s in items:
            raw = s.encode("utf-8")
            offs.append(pos)
            e = bytes([len(s), len(raw)]) + raw + b"\x00"
            enc.append(e)
            pos += len(e)
        blob = b"".join(enc)
        while len(blob) % 4 != 0:
            blob += b"\x00"
        hdr = 28
        start = hdr + 4 * len(items)
        sz = start + len(blob)
        return (
            struct.pack("<HHIIIIII", 0x0001, hdr, sz, len(items), 0, 0x100, start, 0)
            + b"".join(struct.pack("<I", o) for o in offs)
            + blob
        )

    global_pool = make_str_pool(strings)
    by_pkg: dict[int, list[tuple[int, str, str, list[tuple[int, int, str | int]]]]] = {}
    for pkg_id, type_id, lang2, country2, entries in type_configs:
        by_pkg.setdefault(pkg_id, []).append((type_id, lang2, country2, entries))

    pkg_chunks = bytearray()
    for pkg_id, tlist in by_pkg.items():
        type_chunks = bytearray()
        for type_id, lang2, country2, entries in tlist:
            max_idx = max((idx for idx, _, _ in entries), default=-1)
            ecount = max_idx + 1
            entry_map = {idx: (vt, val) for idx, vt, val in entries}
            # ResTable_type header: 20 bytes + 64-byte ResTable_config = 84 bytes
            cfg = bytearray(64)
            struct.pack_into("<I", cfg, 0, 64)
            if lang2:
                cfg[8:10] = lang2.encode("ascii")[:2]
            if country2:
                cfg[10:12] = country2.encode("ascii")[:2]
            thdr = 20 + len(cfg)
            offsets_blob = bytearray()
            entries_blob = bytearray()
            for i in range(ecount):
                if i not in entry_map:
                    offsets_blob += struct.pack("<I", 0xFFFFFFFF)
                else:
                    offsets_blob += struct.pack("<I", len(entries_blob))
                    vt, val = entry_map[i]
                    vdata = add_str(val) if (vt == 0x03 and isinstance(val, str)) else int(val)
                    # ResTable_entry (8 bytes: size=8, flags=0, key=0) + Res_value (8 bytes)
                    entries_blob += struct.pack("<HHIHBBI", 8, 0, 0, 8, 0, vt, vdata)
            estart = thdr + len(offsets_blob)
            tsize = estart + len(entries_blob)
            type_chunks += (
                struct.pack("<HHIBBHI", 0x0201, thdr, tsize, type_id, 0, 0, ecount)
                + struct.pack("<I", estart)
                + bytes(cfg)
                + bytes(offsets_blob)
                + bytes(entries_blob)
            )
        # ResTable_package header = 288 bytes
        phdr = 288
        psize = phdr + len(type_chunks)
        pheader = bytearray(phdr)
        struct.pack_into("<HHI", pheader, 0, 0x0200, phdr, psize)
        struct.pack_into("<I", pheader, 8, pkg_id)
        pkg_chunks += bytes(pheader) + bytes(type_chunks)

    total = 12 + len(global_pool) + len(pkg_chunks)
    return struct.pack("<HHII", 0x0002, 12, total, len(by_pkg)) + global_pool + bytes(pkg_chunks)


def write_apk(path: Path, xml_bytes: bytes | None, arsc_bytes: bytes | None = None) -> None:
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_STORED) as zf:
        if xml_bytes is not None:
            zf.writestr("AndroidManifest.xml", xml_bytes)
        if arsc_bytes is not None:
            zf.writestr("resources.arsc", arsc_bytes)


JAVA_TEST_MAIN = r'''
package adapter.packagemanager;
import android.app.ActivityThread;
import android.content.pm.*;
import android.os.Binder;
import android.os.Process;
import java.io.File;
import java.nio.file.Files;

public class R5bTest {
    static void assertEq(String tag, Object a, Object b) {
        if ((a == null && b != null) || (a != null && !a.equals(b))) {
            throw new AssertionError(tag + ": expected=" + b + " actual=" + a);
        }
    }
    static void assertTrue(String tag, boolean cond) {
        if (!cond) throw new AssertionError(tag + ": expected true");
    }

    public static void main(String[] args) throws Exception {
        // --- Part 1: GmsProviderDirectory + PackageManagerAdapter.bmsAttestsSettingsAbsent ---
        adapter.core.GmsM403Flags.contentEnabled = true;
        PackageManagerAdapter.nativeAttestResult = true;
        GmsPackageQueries.complete = false;
        GmsPackageQueries.snapshotCurrent = true;
        GmsPackageQueries.viewUser = 100;
        GmsPackageQueries.viewTargetUser = 100;
        GmsProviderDirectory.recordsOverride = java.util.List.of();

        // 1a. Positive: ordinary app, authority="settings", same user, BMS attests absent -> proven absent (null)
        assertEq("settings-attested-absent", GmsProviderDirectory.resolve("settings"), null);

        // 1b. Negative: BMS does NOT attest absent -> IncompleteProviderCatalogue
        PackageManagerAdapter.nativeAttestResult = false;
        boolean threwIncomplete = false;
        try {
            GmsProviderDirectory.resolve("settings");
        } catch (GmsProviderDirectory.IncompleteProviderCatalogue expected) {
            threwIncomplete = true;
        }
        assertTrue("settings-unattested-throws", threwIncomplete);

        // 1c. Negative: non-settings authority even when BMS attests absent -> IncompleteProviderCatalogue
        PackageManagerAdapter.nativeAttestResult = true;
        for (String auth : new String[]{"com.thirdparty.unknown", "media", "com.google.settings", "com.google.android.gsf.gservices"}) {
            boolean threw = false;
            try {
                GmsProviderDirectory.resolve(auth);
            } catch (GmsProviderDirectory.IncompleteProviderCatalogue expected) {
                threw = true;
            }
            assertTrue("non-settings-throws:" + auth, threw);
        }

        // 1d. Negative: stale snapshot throws SecurityException even when BMS attests absent
        GmsPackageQueries.snapshotCurrent = false;
        boolean threwStale = false;
        try {
            GmsProviderDirectory.resolve("settings");
        } catch (SecurityException expected) {
            threwStale = true;
        }
        assertTrue("settings-stale-snapshot-throws", threwStale);
        GmsPackageQueries.snapshotCurrent = true;

        // 1e. Negative: GmsM403Flags.content() == false -> bmsAttestsSettingsAbsent() is false
        adapter.core.GmsM403Flags.contentEnabled = false;
        assertTrue("content-off-attests-false", !PackageManagerAdapter.bmsAttestsSettingsAbsent());
        adapter.core.GmsM403Flags.contentEnabled = true;

        // 1f. Negative: native throws UnsatisfiedLinkError -> bmsAttestsSettingsAbsent() returns false
        PackageManagerAdapter.nativeAttestThrows = true;
        assertTrue("native-error-attests-false", !PackageManagerAdapter.bmsAttestsSettingsAbsent());
        PackageManagerAdapter.nativeAttestThrows = false;

        // --- Part 2: AndroidPackageResolver pre-bind own targetSdkVersion bootstrap ---
        File tmpDir = Files.createTempDirectory("r5b-apk-").toFile();
        File baseApk = new File(tmpDir, "base.apk");
        Files.writeString(baseApk.toPath(), "dummy");
        String selfPkg = "com.example.self";
        String otherPkg = "com.example.other";
        int myUid = Process.myUid();
        int myPid = Process.myPid();
        Binder.callingUid = myUid;
        Binder.callingPid = myPid;
        PackageManagerAdapter.routeVisibility = true;
        PackageManagerAdapter.committedSelfJson =
                "{\"name\":\"" + selfPkg + "\",\"uid\":" + myUid + ",\"applicationInfo\":{\"codePath\":\"" + tmpDir.getAbsolutePath() + "\"}}";
        AndroidPackageResolver.fixtureParsedPkg = selfPkg;
        AndroidPackageResolver.fixtureTargetSdk = 34;

        // 2a. Positive: ActivityThread == null, flags == 0, matching self pkg & uid -> targetSdk=34
        ActivityThread.currentThread = null;
        ApplicationInfo ai = AndroidPackageResolver.getApplicationInfo(selfPkg, 0);
        assertTrue("prebind-self-nonnull", ai != null);
        assertEq("prebind-self-targetSdk", ai.targetSdkVersion, 34);

        // 2b. Negative: ActivityThread != null -> pre-bind path bypassed -> fallback returns null
        ActivityThread.currentThread = new ActivityThread();
        assertEq("postbind-bypasses-prebind", AndroidPackageResolver.getApplicationInfo(selfPkg, 0), null);
        ActivityThread.currentThread = null;

        // 2c. Negative: foreign package name -> null
        assertEq("prebind-foreign-denied", AndroidPackageResolver.getApplicationInfo(otherPkg, 0), null);

        // 2d. Negative: non-zero flags -> pre-bind path bypassed -> null
        assertEq("prebind-nonzero-flags-bypassed", AndroidPackageResolver.getApplicationInfo(selfPkg, 128), null);

        // 2e. Negative: UID mismatch in committed record -> null
        PackageManagerAdapter.committedSelfJson =
                "{\"name\":\"" + selfPkg + "\",\"uid\":" + (myUid + 1) + ",\"applicationInfo\":{\"codePath\":\"" + tmpDir.getAbsolutePath() + "\"}}";
        assertEq("prebind-uid-mismatch-denied", AndroidPackageResolver.getApplicationInfo(selfPkg, 0), null);
        PackageManagerAdapter.committedSelfJson =
                "{\"name\":\"" + selfPkg + "\",\"uid\":" + myUid + ",\"applicationInfo\":{\"codePath\":\"" + tmpDir.getAbsolutePath() + "\"}}";

        // 2f. Negative: foreign Binder calling PID -> null
        Binder.callingPid = myPid + 1;
        assertEq("prebind-foreign-pid-denied", AndroidPackageResolver.getApplicationInfo(selfPkg, 0), null);
        Binder.callingPid = myPid;

        // 2g. Negative: parsed APK packageName mismatch -> null
        AndroidPackageResolver.fixtureParsedPkg = otherPkg;
        assertEq("prebind-apk-pkg-mismatch-denied", AndroidPackageResolver.getApplicationInfo(selfPkg, 0), null);
        AndroidPackageResolver.fixtureParsedPkg = selfPkg;

        baseApk.delete();
        tmpDir.delete();
        System.out.println("PASS_R5B_JAVA");
    }
}
'''


def run_java_suite(texts: dict[str, str], jdk: Path) -> tuple[bool, str]:
    with tempfile.TemporaryDirectory(prefix="r5b-java-") as td:
        root = Path(td)
        gpd_resolve = extract_method(texts[GPD], "    private static Resolved resolveInternal(")
        pm_attest = extract_method(texts[PM], "    static boolean bmsAttestsSettingsAbsent(")
        apr_get = extract_method(texts[APR], "    public static ApplicationInfo getApplicationInfo(String pkgName, int flags)")
        apr_pre = extract_method(texts[APR], "    private static ApplicationInfo resolvePreBindOwnApplicationInfo(")

        files = {
            "android/app/ActivityThread.java": """package android.app;
import android.content.Context;
public class ActivityThread {
    public static ActivityThread currentThread;
    public static ActivityThread currentActivityThread() { return currentThread; }
    public static Context currentApplication() { return null; }
    public Context getSystemContext() { return null; }
}""",
            "android/content/Context.java": """package android.content;
import android.content.pm.PackageManager;
public class Context { public PackageManager getPackageManager() { return new PackageManager(); } }""",
            "android/content/res/Resources.java": """package android.content.res;
public class Resources {
    public static class NotFoundException extends RuntimeException {}
    public int getIdentifier(String n, String d, String p) { return 0; }
    public boolean getBoolean(int id) { return false; }
}""",
            "android/content/pm/PackageManager.java": """package android.content.pm;
import android.content.res.Resources;
public class PackageManager {
    public static class NameNotFoundException extends Exception {}
    public Resources getResourcesForApplication(String p) throws NameNotFoundException { return new Resources(); }
}""",
            "android/os/Process.java": """package android.os;
public class Process {
    public static int myUid() { return 20010255; }
    public static int myPid() { return 12345; }
}""",
            "android/os/Binder.java": """package android.os;
public class Binder {
    public static int callingUid = 20010255;
    public static int callingPid = 12345;
    public static int getCallingUid() { return callingUid; }
    public static int getCallingPid() { return callingPid; }
}""",
            "android/os/Build.java": """package android.os;
public class Build { public static class VERSION { public static int SDK_INT = 36; } }""",
            "android/content/pm/ApplicationInfo.java": """package android.content.pm;
public class ApplicationInfo { public String packageName; public int targetSdkVersion; public int uid; public boolean enabled = true; }""",
            "android/content/pm/ProviderInfo.java": """package android.content.pm;
public class ProviderInfo { public String name; public String packageName; public String processName; public String authority; public ApplicationInfo applicationInfo; }""",
            "android/content/pm/pkg/FrameworkPackageUserState.java": """package android.content.pm.pkg;
public class FrameworkPackageUserState { public static final Object DEFAULT = new Object(); }""",
            "android/content/pm/PackageParser.java": """package android.content.pm;
import android.content.pm.pkg.FrameworkPackageUserState;
public class PackageParser {
    public static class Package { public String packageName; public int targetSdk; }
    public static ApplicationInfo generateApplicationInfo(Package p, int flags, Object state, int user) {
        ApplicationInfo ai = new ApplicationInfo();
        ai.packageName = p.packageName;
        ai.targetSdkVersion = p.targetSdk;
        return ai;
    }
}""",
            "org/json/JSONObject.java": r"""package org.json;
import java.util.*;
import java.util.regex.*;
public class JSONObject {
    private final String raw;
    public JSONObject(String raw) { this.raw = raw; }
    public String optString(String k, String def) {
        Matcher m = Pattern.compile("\"" + Pattern.quote(k) + "\"\\s*:\\s*\"([^\"]*)\"").matcher(raw);
        return m.find() ? m.group(1) : def;
    }
    public int optInt(String k, int def) {
        Matcher m = Pattern.compile("\"" + Pattern.quote(k) + "\"\\s*:\\s*(-?\\d+)").matcher(raw);
        return m.find() ? Integer.parseInt(m.group(1)) : def;
    }
    public JSONObject optJSONObject(String k) {
        int i = raw.indexOf("\"" + k + "\"");
        if (i < 0) return null;
        int b = raw.indexOf('{', i);
        if (b < 0) return null;
        int e = raw.indexOf('}', b);
        if (e < 0) return null;
        return new JSONObject(raw.substring(b, e + 1));
    }
}""",
            "adapter/core/GmsM403Flags.java": """package adapter.core;
public class GmsM403Flags {
    public static boolean contentEnabled = true;
    public static boolean content() { return contentEnabled; }
}""",
            "adapter/contentprovider/GservicesProviderPolicy.java": """package adapter.contentprovider;
import java.util.*;
public class GservicesProviderPolicy {
    public static final String GSERVICES = "com.google.android.gsf.gservices";
    public static final String SETTINGS = "com.google.settings";
    public static final String GMS = "com.google.android.gms";
    public enum Status { ABSENT, RESOLVED }
    public static class Provider {
        public String packageName, component;
        public Provider(String a, String p, String c, String pr, int u, int tu, long t, boolean e, boolean ok) { packageName = p; component = c; }
    }
    public static class Resolution { public Status status = Status.ABSENT; public Provider provider; }
    public static Resolution resolve(int u, String a, Boolean sw, int sdk, List<Provider> p) { return new Resolution(); }
}""",
            "adapter/packagemanager/BmsInstallationIdentity.java": """package adapter.packagemanager;
public class BmsInstallationIdentity { public String packageName; public int uid; public long installTime; }""",
            "adapter/packagemanager/GmsPackageQueries.java": """package adapter.packagemanager;
public class GmsPackageQueries {
    public static boolean complete = false;
    public static boolean snapshotCurrent = true;
    public static int viewUser = 100;
    public static int viewTargetUser = 100;
    static void populateAdmittedCoreEntries(View v, PackageManagerAdapter.PackageReadRoute r) {}
    static class View {
        final int user = viewUser;
        final int targetUser = viewTargetUser;
        final boolean complete = GmsPackageQueries.complete;
        boolean foreignCoreUnreadable = false;
        View(Object o, boolean m, boolean d, int tu) {}
        boolean visible(String p) { return true; }
        void requireSnapshotCurrent() { if (!snapshotCurrent) throw new SecurityException("stale"); }
    }
}""",
            "adapter/packagemanager/PackageManagerAdapter.java": f"""package adapter.packagemanager;
public class PackageManagerAdapter {{
    public static boolean nativeAttestResult = false;
    public static boolean nativeAttestThrows = false;
    public static boolean routeVisibility = true;
    public static String committedSelfJson = "";
    record PackageReadRoute(boolean admitted, boolean visibility, boolean content, boolean m403, boolean d2, int targetUser) {{
        PackageReadRoute() {{ this(false, routeVisibility, true, true, true, 100); }}
    }}
    static PackageReadRoute packageReadRoute() {{ return new PackageReadRoute(); }}
    private static boolean nativeAttestSettingsAbsent() {{
        if (nativeAttestThrows) throw new UnsatisfiedLinkError("no jni");
        return nativeAttestResult;
    }}
    static String gmsCommittedBundleInfo(String pkg) {{
        if (!committedSelfJson.contains("\\"name\\":\\"" + pkg + "\\"")) {{
            throw new SecurityException("foreign");
        }}
        return committedSelfJson;
    }}
{pm_attest}
}}""",
            "adapter/packagemanager/GmsProviderDirectory.java": f"""package adapter.packagemanager;
import adapter.contentprovider.GservicesProviderPolicy;
import android.app.ActivityThread;
import android.content.Context;
import android.content.pm.*;
import java.util.*;
public class GmsProviderDirectory {{
    public static List<Resolved> recordsOverride = List.of();
    public static final class Resolved {{
        public ProviderInfo info;
        public BmsInstallationIdentity identity;
        public boolean enabled, catalogueBacked, foreignCore;
        public void requireEnabledCurrent() {{}}
    }}
    public static final class IncompleteProviderCatalogue extends IllegalStateException {{
        public IncompleteProviderCatalogue() {{ super("incomplete"); }}
    }}
    private static List<Resolved> records(GmsPackageQueries.View v, String a, PackageManagerAdapter.PackageReadRoute r) {{
        return recordsOverride;
    }}
    public static Resolved resolve(String authority) {{
        return resolveInternal(authority, PackageManagerAdapter.packageReadRoute(), true);
    }}
{gpd_resolve}
}}""",
            "adapter/packagemanager/AndroidPackageResolver.java": f"""package adapter.packagemanager;
import android.content.pm.*;
import android.content.pm.pkg.FrameworkPackageUserState;
import java.io.File;
import org.json.JSONObject;
public class AndroidPackageResolver {{
    public static final String PLATFORM_PACKAGE = "android";
    public static String fixtureParsedPkg = "com.example.self";
    public static int fixtureTargetSdk = 34;
    public static boolean isEnabledNow(ProviderInfo i) {{ return true; }}
    private static String resolveBaseApkPath(String cp, String pkg) {{ return null; }}
    private static int adjustFlags(int f) {{ return f; }}
    private static PackageParser.Package parseApk(String apk) {{
        PackageParser.Package p = new PackageParser.Package();
        p.packageName = fixtureParsedPkg;
        p.targetSdk = fixtureTargetSdk;
        return p;
    }}
    static ApplicationInfo getApplicationInfo(String pkgName, int flags, PackageManagerAdapter.PackageReadRoute route) {{
        return null; // fallback in test returns null so only pre-bind own path can succeed
    }}
{apr_get}
{apr_pre}
}}""",
            "adapter/packagemanager/R5bTest.java": JAVA_TEST_MAIN,
        }
        src_paths = []
        for rel, content in files.items():
            p = root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content)
            src_paths.append(str(p))
        classes = root / "classes"
        classes.mkdir()
        c = subprocess.run(
            [str(jdk / "javac"), "-d", str(classes), *src_paths],
            capture_output=True, text=True,
        )
        if c.returncode != 0:
            return False, f"javac failed:\n{c.stderr}"
        r = subprocess.run(
            [str(jdk / "java"), "-cp", str(classes), "adapter.packagemanager.R5bTest"],
            capture_output=True, text=True,
        )
        ok = r.returncode == 0 and "PASS_R5B_JAVA" in r.stdout
        return ok, (r.stdout + r.stderr).strip()


CPP_HARNESS = r'''
#include <iostream>
#include <fstream>
#include <sstream>
#include <string>
#include <vector>
#include <cstring>
#include <cstdint>
#include <algorithm>
#include <dirent.h>
#include <sys/stat.h>
#include "unzip.h"
#include "axml_parser.h"
#include "arsc_resolver.h"

namespace oh_adapter {
static unzFile OpenApkInput(const char* path) {
    return unzOpen(path);
}
}

// SPLICED_FUNC_BEGIN
__SPLICED_FUNC__
// SPLICED_FUNC_END

int main(int argc, char** argv) {
    if (argc != 3) return 99;
    int rc = oh_adapter_dir_has_provider_authority(argv[1], argv[2]);
    std::cout << rc << "\n";
    return 0;
}
'''

UNZIP_STUB_H = r'''#pragma once
#include <cstdint>
#include <cstring>
#include <fstream>
#include <string>
#include <vector>

struct FakeUnz { std::vector<uint8_t> data; std::vector<uint8_t> entry; };
using unzFile = FakeUnz*;
struct unz_file_info { unsigned long uncompressed_size; };
constexpr int UNZ_OK = 0;
constexpr int UNZ_END_OF_LIST_OF_FILE = -100;

inline unzFile unzOpen(const char* path) {
    std::ifstream f(path, std::ios::binary);
    if (!f) return nullptr;
    auto* u = new FakeUnz();
    u->data.assign(std::istreambuf_iterator<char>(f), std::istreambuf_iterator<char>());
    return u;
}
inline int unzLocateFile(unzFile u, const char* name, int) {
    if (!u) return -1;
    const auto& d = u->data;
    size_t i = 0;
    while (i + 30 <= d.size()) {
        if (d[i]=='P' && d[i+1]=='K' && d[i+2]==3 && d[i+3]==4) {
            uint16_t method = d[i+8] | (d[i+9] << 8);
            uint32_t csz = d[i+18] | (d[i+19]<<8) | (d[i+20]<<16) | (d[i+21]<<24);
            uint16_t nlen = d[i+26] | (d[i+27] << 8);
            uint16_t xlen = d[i+28] | (d[i+29] << 8);
            size_t dataOff = i + 30 + nlen + xlen;
            if (dataOff + csz > d.size()) return -1;
            std::string fn(reinterpret_cast<const char*>(&d[i+30]), nlen);
            if (fn == name && method == 0) {
                u->entry.assign(d.begin() + dataOff, d.begin() + dataOff + csz);
                return UNZ_OK;
            }
            i = dataOff + csz;
        } else {
            break;
        }
    }
    return UNZ_END_OF_LIST_OF_FILE;
}
inline int unzGetCurrentFileInfo(unzFile u, unz_file_info* info, char*, unsigned long, void*, unsigned long, char*, unsigned long) {
    if (!u || !info) return -1;
    info->uncompressed_size = u->entry.size();
    return UNZ_OK;
}
inline int unzOpenCurrentFile(unzFile) { return UNZ_OK; }
inline int unzReadCurrentFile(unzFile u, void* buf, unsigned int len) {
    if (!u || len > u->entry.size()) return -1;
    std::memcpy(buf, u->entry.data(), len);
    return static_cast<int>(len);
}
inline int unzCloseCurrentFile(unzFile) { return UNZ_OK; }
inline int unzClose(unzFile u) { delete u; return UNZ_OK; }
'''


def run_cpp_suite(texts: dict[str, str]) -> tuple[bool, str]:
    entry_src = texts[ENTRY_CPP]
    arsc_src = texts[ARSC_CPP]
    marker = "constexpr uint32_t kAttrAuthorities = 0x01010018;"
    start = entry_src.rindex("namespace {", 0, entry_src.index(marker))
    spliced = entry_src[start:]
    with tempfile.TemporaryDirectory(prefix="r5b-cpp-") as td:
        root = Path(td)
        main_cpp = root / "test_main.cpp"
        main_cpp.write_text(CPP_HARNESS.replace("__SPLICED_FUNC__", spliced))
        arsc_tmp = root / "arsc_resolver.cpp"
        arsc_tmp.write_text(arsc_src)
        stub_inc = root / "inc"
        (stub_inc / "hilog").mkdir(parents=True)
        (stub_inc / "hilog" / "log.h").write_text("#pragma once\n#define OH_ADAPTER_DOMAIN_NATIVE 0\n")
        (stub_inc / "unzip.h").write_text(UNZIP_STUB_H)
        (stub_inc / "parameters.h").write_text(
            "#pragma once\n#include <string>\nnamespace OHOS { namespace system {\n"
            "inline std::string GetParameter(const std::string&, const std::string& d) { return d; }\n"
            "}}\n"
        )
        (stub_inc / "oh_adapter_log.h").write_text(
            "#pragma once\n#define LOGD(...) ((void)0)\n#define LOGI(...) ((void)0)\n"
            "#define LOGW(...) ((void)0)\n#define LOGE(...) ((void)0)\n"
        )
        bin_path = root / "test_bin"
        jni_dir = ROOT / "src/framework/app-bridge/package-manager/jni"
        c = subprocess.run(
            ["g++", "-std=c++17", "-I", str(stub_inc), "-I", str(jni_dir),
             str(main_cpp), str(arsc_tmp), str(ROOT / AXML_CPP), "-o", str(bin_path)],
            capture_output=True, text=True,
        )
        if c.returncode != 0:
            return False, f"g++ failed:\n{c.stderr}"

        def run_dir(d: Path) -> int:
            r = subprocess.run([str(bin_path), str(d), "settings"], capture_output=True, text=True)
            if r.returncode != 0:
                raise AssertionError(f"bin rc={r.returncode} err={r.stderr}")
            return int(r.stdout.strip())

        ATTR_AUTH = 0x01010018
        # Case 1: clean APK with non-settings provider + <queries><provider android:authorities="settings"/> -> 0
        d1 = root / "clean"
        d1.mkdir()
        xml_clean = build_axml([
            ("manifest", []),
            ("queries", []),
            ("provider", [("authorities", ATTR_AUTH, 0x03, "settings")]),
            ("/provider", []),
            ("/queries", []),
            ("application", []),
            ("provider", [("authorities", ATTR_AUTH, 0x03, "com.example.fileprovider")]),
            ("/provider", []),
            ("/application", []),
            ("/manifest", []),
        ])
        write_apk(d1 / "base.apk", xml_clean)
        if run_dir(d1) != 0:
            return False, "clean APK should return 0 (queries/provider must be ignored)"

        # Case 2: base.apk declares settings -> 1
        d2 = root / "base_claims"
        d2.mkdir()
        xml_claims = build_axml([
            ("manifest", []),
            ("application", []),
            ("provider", [("authorities", ATTR_AUTH, 0x03, "settings")]),
            ("/provider", []),
            ("/application", []),
            ("/manifest", []),
        ])
        write_apk(d2 / "base.apk", xml_claims)
        if run_dir(d2) != 1:
            return False, "base claiming settings must return 1"

        # Case 3: split_feature.apk declares foo; settings ;bar -> 1
        d3 = root / "split_claims"
        d3.mkdir()
        write_apk(d3 / "base.apk", xml_clean)
        xml_split = build_axml([
            ("manifest", []),
            ("application", []),
            ("provider", [("authorities", ATTR_AUTH, 0x03, "foo; settings ;bar")]),
            ("/provider", []),
            ("/application", []),
            ("/manifest", []),
        ])
        write_apk(d3 / "split_feature.apk", xml_split)
        if run_dir(d3) != 1:
            return False, "split claiming settings in semicolon list must return 1"

        # Case 4a: unresolved TYPE_REFERENCE authority (no resources.arsc) -> fail closed (1)
        d4 = root / "ref_unresolved"
        d4.mkdir()
        xml_ref = build_axml([
            ("manifest", []),
            ("application", []),
            ("provider", [("authorities", ATTR_AUTH, 0x01, 0x7F1300FF)]),
            ("/provider", []),
            ("/application", []),
            ("/manifest", []),
        ])
        write_apk(d4 / "base.apk", xml_ref)
        if run_dir(d4) != 1:
            return False, "unresolved TYPE_REFERENCE authority must fail closed (1)"

        # Case 4b: TYPE_REFERENCE resolved across configs to safe string (e.g. Canva FileProvider) -> 0
        d4b = root / "ref_safe"
        d4b.mkdir()
        arsc_safe = build_arsc([
            (0x7F, 0x13, "", "", [(0x00FF, 0x03, "com.canva.editor.fileprovider")]),
            (0x7F, 0x13, "zh", "HK", [(0x00FF, 0x03, "com.canva.editor.fileprovider.hk")]),
        ])
        write_apk(d4b / "base.apk", xml_ref, arsc_safe)
        write_apk(d4b / "split_config.arm64_v8a.apk", xml_clean)  # ABI split without resources.arsc
        if run_dir(d4b) != 0:
            return False, "resolved safe TYPE_REFERENCE authority must return 0"

        # Case 4c: TYPE_REFERENCE safe in default config, hidden 'settings' in zh-HK locale config -> 1
        d4c = root / "ref_locale_settings"
        d4c.mkdir()
        arsc_locale_evil = build_arsc([
            (0x7F, 0x13, "", "", [(0x00FF, 0x03, "com.evil.fileprovider")]),
            (0x7F, 0x13, "zh", "HK", [(0x00FF, 0x03, "com.evil.fp;settings")]),
        ])
        write_apk(d4c / "base.apk", xml_ref, arsc_locale_evil)
        if run_dir(d4c) != 1:
            return False, "locale-variant settings claim via TYPE_REFERENCE must return 1"

        # Case 4d: TYPE_REFERENCE safe in base.apk, overridden to 'settings' in split_config.zh.apk -> 1
        d4d = root / "ref_split_override"
        d4d.mkdir()
        arsc_split_evil = build_arsc([
            (0x7F, 0x13, "zh", "", [(0x00FF, 0x03, "settings")]),
        ])
        write_apk(d4d / "base.apk", xml_ref, arsc_safe)
        write_apk(d4d / "split_config.zh.apk", xml_clean, arsc_split_evil)
        if run_dir(d4d) != 1:
            return False, "split-APK ARSC override claiming settings must return 1"

        # Case 4e: TYPE_REFERENCE pointing to non-string (TYPE_INT_DEC) -> fail closed (1)
        d4e = root / "ref_non_string"
        d4e.mkdir()
        arsc_int = build_arsc([
            (0x7F, 0x13, "", "", [(0x00FF, 0x10, 42)]),
        ])
        write_apk(d4e / "base.apk", xml_ref, arsc_int)
        if run_dir(d4e) != 1:
            return False, "TYPE_REFERENCE pointing to non-string must fail closed (1)"

        # Case 5: corrupt/missing base.apk -> -1
        d5 = root / "missing_base"
        d5.mkdir()
        write_apk(d5 / "split_only.apk", xml_clean)
        if run_dir(d5) != -1:
            return False, "dir without base.apk must return -1"

        d6 = root / "corrupt_xml"
        d6.mkdir()
        write_apk(d6 / "base.apk", b"\x00\x01\x02\x03bad")
        if run_dir(d6) != -1:
            return False, "corrupt AXML must return -1"

    return True, "PASS_R5B_CPP"


def run_structural_checks(texts: dict[str, str]) -> tuple[bool, str]:
    cli = texts[BMS_CLI]
    patch = texts[BMS_PATCH]
    checks = [
        ("bms-client-flag", "kAttestSettingsAbsentFlag = 0x40000000" in cli),
        ("bms-client-empty-check", "return status == 0 && records.empty();" in cli),
        ("bms-patch-clear-infos", "bundleInfos.clear();" in patch),
        ("bms-patch-flag", "ADAPTER_FLAG_ATTEST_SETTINGS_ABSENT = 0x40000000" in patch),
        ("bms-patch-user-check", "if (userId != callerUser)" in patch),
        ("bms-patch-caller-verified", "if (!callerVerified)" in patch),
        ("bms-patch-toctou-recheck", "afterRows != beforeRows" in patch),
        ("bms-patch-dir-stamp-recheck", "afterStamp != stamp" in patch),
    ]
    for name, ok in checks:
        if not ok:
            return False, f"structural check failed: {name}"
    return True, "PASS_R5B_STRUCTURAL"


MUTANTS = [
    ("R5B-M1-attest-non-settings", GPD,
     'if("settings".equals(authority)&&view.targetUser==view.user',
     'if(authority!=null&&view.targetUser==view.user'),
    ("R5B-M2-skip-snapshot-recheck", GPD,
     'view.requireSnapshotCurrent();\n                return null;',
     'return null;'),
    ("R5B-M3-attest-without-content-flag", PM,
     'if (!adapter.core.GmsM403Flags.content()) return false;',
     'if (false) return false;'),
    ("R5B-M4-prebind-after-activitythread", APR,
     '&& android.app.ActivityThread.currentActivityThread() == null)',
     '&& true)'),
    ("R5B-M5-prebind-allow-nonzero-flags", APR,
     'if (flags == 0 && route.visibility()',
     'if (route.visibility()'),
    ("R5B-M6-prebind-drop-uid-check", APR,
     'if (rec.optInt("uid", -1) != android.os.Process.myUid()) return null;',
     '// dropped uid check'),
    ("R5B-M7-prebind-drop-calling-pid-check", APR,
     'if (android.os.Binder.getCallingPid() != android.os.Process.myPid()',
     'if (false'),
    ("R5B-M8-prebind-drop-apk-pkg-check", APR,
     'if (parsed == null || !pkgName.equals(parsed.packageName)) return null;',
     'if (parsed == null) return null;'),
    ("R5B-M9-cpp-allow-unresolved-reference", ENTRY_CPP,
     'if (resolvedValues.empty()) {\n                            return 1;',
     'if (resolvedValues.empty()) {\n                            continue;'),
    ("R5B-M10-cpp-skip-base-required", ENTRY_CPP,
     'if (!hasBase || apkFiles.empty()) {',
     'if (apkFiles.empty()) {'),
    ("R5B-M11-bms-client-drop-empty-check", BMS_CLI,
     'return status == 0 && records.empty();',
     'return status == 0;'),
    ("R5B-M12-bms-patch-drop-toctou-recheck", BMS_PATCH,
     '!callerStillVerified || afterRows != beforeRows)',
     '!callerStillVerified)'),
    ("R5B-M13-arsc-stop-after-first-config", ARSC_CPP,
     'outValues.push_back(std::move(s));\n                                    foundAny = true;',
     'outValues.push_back(std::move(s));\n                                    return ArscStringScanStatus::kResolvedAllStrings;'),
    ("R5B-M14-cpp-skip-split-arsc-check", ENTRY_CPP,
     'for (const auto& candApk : allApks) {',
     'for (const auto& candApk : std::vector<std::string>{apkPath}) {'),
    ("R5B-M15-arsc-ignore-nonstring-entry", ARSC_CPP,
     '} else {\n                                    return ArscStringScanStatus::kError;',
     '} else {\n                                    outValues.push_back("ignored"); foundAny = true;'),
]


def run_all(texts: dict[str, str], jdk: Path) -> tuple[bool, str]:
    for fn in (lambda: run_java_suite(texts, jdk), lambda: run_cpp_suite(texts), lambda: run_structural_checks(texts)):
        ok, msg = fn()
        if not ok:
            return False, msg
    return True, "ALL_PASS"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest-mutations", action="store_true")
    args = ap.parse_args()
    jdk = hostreq.jdk_bin(__file__)
    paths = [GPD, PM, APR, ENTRY_CPP, ARSC_CPP, BMS_CLI, BMS_PATCH]
    original = {p: (ROOT / p).read_text() for p in paths}
    ok, msg = run_all(original, jdk)
    if not ok:
        print(f"FAIL production: {msg}", file=sys.stderr)
        return 1
    print("PASS r5b-java")
    print("PASS r5b-cpp")
    print("PASS r5b-structural")
    if not args.selftest_mutations:
        return 0
    killed = 0
    for name, path, before, after in MUTANTS:
        if before not in original[path]:
            print(f"BADPAT {name}: anchor missing in {path}", file=sys.stderr)
            return 2
        mutated = dict(original)
        mutated[path] = original[path].replace(before, after, 1)
        m_ok, m_msg = run_all(mutated, jdk)
        if m_ok:
            print(f"SURVIVED {name}", file=sys.stderr)
            return 1
        killed += 1
        print(f"{name} KILLED")
    print(f"MUTANTS {killed}/{len(MUTANTS)} KILLED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
