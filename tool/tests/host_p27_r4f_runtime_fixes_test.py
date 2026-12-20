#!/usr/bin/env python3
"""Host regression tests for Priority 1 (gms_d2 live-silicon) & Priority 2 (L4 runtime) fixes:

  1. OHBundleMgrClient::getCommittedInstallation() emits "longVersionCode" in both branches.
  2. AppSchedulerBridge Want->Intent preserves both data URI and MIME type via setDataAndType().
  3. oh_input_bridge.cpp mapOhKeyCodeToAndroid() & computeAndroidMetaState() compiled with g++
     and cross-checked against vendored OH MMI key_event.cpp definitions.
  4. GmsProviderDirectory.openPublishBatch() + GmsPackageQueries.View.requireEntryCurrent()
     avoid O(N^2) GmsBmsCatalogue.current() storms on core app startup while preserving
     collision/GServices fallbacks, self re-checks, and readPinnedForeign() full signature checks.
  5. bundle_mgr_host_impl.gms-m403-catalogue.cpp.patch avoids map deep copies on lockedInfos.
  6. AndroidPackageResolver.readManifest(fullVersion=true) uses D2ManifestCache with stamp + racy guard.

Run: python3 tool/tests/host_p27_r4f_runtime_fixes_test.py
"""
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq  # noqa: E402

NAME = "host_p27_r4f_runtime_fixes_test"
ROOT = Path(__file__).resolve().parents[2]


def test_committed_installation_long_version_code():
    src = (ROOT / "src/framework/app-bridge/package-manager/jni/oh_bundle_mgr_client.cpp").read_text()
    m = re.search(
        r"std::string OHBundleMgrClient::getCommittedInstallation\(.*?\n\}",
        src,
        re.S,
    )
    assert m is not None, "getCommittedInstallation not found"
    body = m.group(0)
    assert body.count('"longVersionCode"') >= 2, (
        "getCommittedInstallation must emit longVersionCode in both shared-GMS and ordinary branches"
    )
    assert "static_cast<uint64_t>(info.versionCode)" in body
    print("  [1/10] getCommittedInstallation longVersionCode: PASS")


def test_want_to_intent_set_data_and_type(javac: str, java: str):
    src = (ROOT / "src/framework/app-bridge/activity/java/AppSchedulerBridge.java").read_text()
    m = re.search(
        r"// data uri \+ mime type:.*?(?=\n\s*// parameters)",
        src,
        re.S,
    )
    assert m is not None, "Want uri+type block not found in AppSchedulerBridge.java"
    snippet = m.group(0)

    driver = f"""
import java.util.*;

public class WantIntentTest {{
    static class Uri {{
        final String s;
        Uri(String s) {{ this.s = s; }}
        static Uri parse(String s) {{ return new Uri(s); }}
        public String toString() {{ return s; }}
    }}
    static class Intent {{
        Uri mData;
        String mType;
        // Exact AOSP android.content.Intent semantics: setType clears mData, setData clears mType!
        Intent setData(Uri d) {{ mData = d; mType = null; return this; }}
        Intent setType(String t) {{ mData = null; mType = t; return this; }}
        Intent setDataAndType(Uri d, String t) {{ mData = d; mType = t; return this; }}
    }}
    static class JSONObject {{
        final Map<String, String> map = new HashMap<>();
        String optString(String k, String def) {{ return map.getOrDefault(k, def); }}
    }}
    static Intent runBlock(String uriIn, String typeIn) {{
        JSONObject w = new JSONObject();
        if (uriIn != null) w.map.put("uri", uriIn);
        if (typeIn != null) w.map.put("type", typeIn);
        Intent intent = new Intent();
        {snippet.replace("android.net.Uri", "Uri")}
        return intent;
    }}
    public static void main(String[] args) {{
        Intent both = runBlock("file:///data/app/el2/100/base/org.videolan.vlc/files/wl_l4_test.mp4", "video/mp4");
        if (both.mData == null || !both.mData.toString().endsWith("wl_l4_test.mp4"))
            throw new AssertionError("data wiped when both uri and type set: " + both.mData);
        if (!"video/mp4".equals(both.mType))
            throw new AssertionError("type lost when both uri and type set: " + both.mType);

        Intent uriOnly = runBlock("https://example.org/watch?v=1", "");
        if (uriOnly.mData == null || uriOnly.mType != null)
            throw new AssertionError("uri-only mismatch");

        Intent typeOnly = runBlock("", "text/plain");
        if (typeOnly.mData != null || !"text/plain".equals(typeOnly.mType))
            throw new AssertionError("type-only mismatch");

        Intent neither = runBlock("", "");
        if (neither.mData != null || neither.mType != null)
            throw new AssertionError("empty want mismatch");
        System.out.println("WANT_INTENT_PASS");
    }}
}}
"""
    with tempfile.TemporaryDirectory(prefix="want-intent-") as td:
        p = Path(td) / "WantIntentTest.java"
        p.write_text(driver)
        c = subprocess.run([javac, "--release", "17", str(p)], capture_output=True, text=True)
        assert c.returncode == 0, f"javac failed:\n{c.stderr}"
        r = subprocess.run([java, "-cp", td, "WantIntentTest"], capture_output=True, text=True)
        assert r.returncode == 0 and "WANT_INTENT_PASS" in r.stdout, f"run failed:\n{r.stderr}"
    print("  [2/10] AppSchedulerBridge Want->Intent setDataAndType: PASS")


def test_oh_input_bridge_keycodes(cxx: str):
    bridge_src = (ROOT / "src/framework/app-bridge/window/jni/oh_input_bridge.cpp").read_text()
    key_event_cpp = (
        ROOT
        / "src/framework/oh-kit/mmi/pristine/foundation/multimodalinput/input/frameworks/proxy/events/src/key_event.cpp"
    ).read_text()

    # Parse actual OHOS KeyEvent::KEYCODE_* integer values from vendored key_event.cpp
    oh_codes = {
        m.group(1): int(m.group(2))
        for m in re.finditer(r"const int32_t KeyEvent::(KEYCODE_[A-Z0-9_]+)\s*=\s*(-?\d+);", key_event_cpp)
    }
    assert oh_codes.get("KEYCODE_ENTER") == 2054, f"unexpected KEYCODE_ENTER: {oh_codes.get('KEYCODE_ENTER')}"
    assert oh_codes.get("KEYCODE_A") == 2017
    assert oh_codes.get("KEYCODE_DEL") == 2055

    # Extract mapOhKeyCodeToAndroid + computeAndroidMetaState verbatim from oh_input_bridge.cpp
    m_map = re.search(
        r"inline int32_t mapOhKeyCodeToAndroid\(int32_t ohKeyCode\).*?inline int32_t computeAndroidMetaState\(.*?\n\}",
        bridge_src,
        re.S,
    )
    assert m_map is not None, "key mapping helpers not found in oh_input_bridge.cpp"
    funcs = m_map.group(0)

    # Standard AOSP <android/keycodes.h> & <android/input.h> constants used by the helpers
    aosp_hdr = """
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <vector>

enum {
    AKEYCODE_HOME = 3, AKEYCODE_BACK = 4, AKEYCODE_CALL = 5, AKEYCODE_ENDCALL = 6,
    AKEYCODE_0 = 7, AKEYCODE_9 = 16, AKEYCODE_STAR = 17, AKEYCODE_POUND = 18,
    AKEYCODE_DPAD_UP = 19, AKEYCODE_DPAD_DOWN = 20, AKEYCODE_DPAD_LEFT = 21,
    AKEYCODE_DPAD_RIGHT = 22, AKEYCODE_DPAD_CENTER = 23,
    AKEYCODE_VOLUME_UP = 24, AKEYCODE_VOLUME_DOWN = 25, AKEYCODE_POWER = 26,
    AKEYCODE_CAMERA = 27, AKEYCODE_CLEAR = 28,
    AKEYCODE_A = 29, AKEYCODE_Z = 54,
    AKEYCODE_COMMA = 55, AKEYCODE_PERIOD = 56, AKEYCODE_ALT_LEFT = 57, AKEYCODE_ALT_RIGHT = 58,
    AKEYCODE_SHIFT_LEFT = 59, AKEYCODE_SHIFT_RIGHT = 60, AKEYCODE_TAB = 61, AKEYCODE_SPACE = 62,
    AKEYCODE_SYM = 63, AKEYCODE_EXPLORER = 64, AKEYCODE_ENVELOPE = 65, AKEYCODE_ENTER = 66,
    AKEYCODE_DEL = 67, AKEYCODE_GRAVE = 68, AKEYCODE_MINUS = 69, AKEYCODE_EQUALS = 70,
    AKEYCODE_LEFT_BRACKET = 71, AKEYCODE_RIGHT_BRACKET = 72, AKEYCODE_BACKSLASH = 73,
    AKEYCODE_SEMICOLON = 74, AKEYCODE_APOSTROPHE = 75, AKEYCODE_SLASH = 76, AKEYCODE_AT = 77,
    AKEYCODE_HEADSETHOOK = 79, AKEYCODE_FOCUS = 80, AKEYCODE_PLUS = 81, AKEYCODE_MENU = 82,
    AKEYCODE_NOTIFICATION = 83, AKEYCODE_SEARCH = 84, AKEYCODE_MEDIA_PLAY_PAUSE = 85,
    AKEYCODE_MEDIA_STOP = 86, AKEYCODE_MEDIA_NEXT = 87, AKEYCODE_MEDIA_PREVIOUS = 88,
    AKEYCODE_MEDIA_REWIND = 89, AKEYCODE_MEDIA_FAST_FORWARD = 90, AKEYCODE_MUTE = 91,
    AKEYCODE_PAGE_UP = 92, AKEYCODE_PAGE_DOWN = 93,
    AKEYCODE_BUTTON_A = 96, AKEYCODE_BUTTON_B = 97, AKEYCODE_BUTTON_C = 98,
    AKEYCODE_BUTTON_X = 99, AKEYCODE_BUTTON_Y = 100, AKEYCODE_BUTTON_Z = 101,
    AKEYCODE_BUTTON_L1 = 102, AKEYCODE_BUTTON_R1 = 103, AKEYCODE_BUTTON_L2 = 104,
    AKEYCODE_BUTTON_R2 = 105, AKEYCODE_BUTTON_THUMBL = 106, AKEYCODE_BUTTON_THUMBR = 107,
    AKEYCODE_BUTTON_START = 108, AKEYCODE_BUTTON_SELECT = 109, AKEYCODE_BUTTON_MODE = 110,
    AKEYCODE_ESCAPE = 111, AKEYCODE_FORWARD_DEL = 112,
    AKEYCODE_CTRL_LEFT = 113, AKEYCODE_CTRL_RIGHT = 114,
    AKEYCODE_CAPS_LOCK = 115, AKEYCODE_SCROLL_LOCK = 116,
    AKEYCODE_META_LEFT = 117, AKEYCODE_META_RIGHT = 118, AKEYCODE_FUNCTION = 119,
    AKEYCODE_SYSRQ = 120, AKEYCODE_BREAK = 121,
    AKEYCODE_MOVE_HOME = 122, AKEYCODE_MOVE_END = 123, AKEYCODE_INSERT = 124,
    AKEYCODE_FORWARD = 125, AKEYCODE_MEDIA_PLAY = 126, AKEYCODE_MEDIA_PAUSE = 127,
    AKEYCODE_MEDIA_CLOSE = 128, AKEYCODE_MEDIA_EJECT = 129, AKEYCODE_MEDIA_RECORD = 130,
    AKEYCODE_F1 = 131, AKEYCODE_F12 = 142, AKEYCODE_NUM_LOCK = 143,
    AKEYCODE_NUMPAD_0 = 144, AKEYCODE_NUMPAD_9 = 153,
    AKEYCODE_NUMPAD_DIVIDE = 154, AKEYCODE_NUMPAD_MULTIPLY = 155,
    AKEYCODE_NUMPAD_SUBTRACT = 156, AKEYCODE_NUMPAD_ADD = 157,
    AKEYCODE_NUMPAD_DOT = 158, AKEYCODE_NUMPAD_COMMA = 159,
    AKEYCODE_NUMPAD_ENTER = 160, AKEYCODE_NUMPAD_EQUALS = 161,
    AKEYCODE_NUMPAD_LEFT_PAREN = 162, AKEYCODE_NUMPAD_RIGHT_PAREN = 163,
    AKEYCODE_VOLUME_MUTE = 164,
};
enum {
    AMETA_NONE = 0,
    AMETA_ALT_ON = 0x02, AMETA_ALT_LEFT_ON = 0x10, AMETA_ALT_RIGHT_ON = 0x20,
    AMETA_SHIFT_ON = 0x01, AMETA_SHIFT_LEFT_ON = 0x40, AMETA_SHIFT_RIGHT_ON = 0x80,
    AMETA_FUNCTION_ON = 0x08,
    AMETA_CTRL_ON = 0x1000, AMETA_CTRL_LEFT_ON = 0x2000, AMETA_CTRL_RIGHT_ON = 0x4000,
    AMETA_META_ON = 0x10000, AMETA_META_LEFT_ON = 0x20000, AMETA_META_RIGHT_ON = 0x40000,
    AMETA_CAPS_LOCK_ON = 0x100000, AMETA_NUM_LOCK_ON = 0x200000, AMETA_SCROLL_LOCK_ON = 0x400000,
};
"""
    checks = [
        ("KEYCODE_HOME", "AKEYCODE_HOME"),
        ("KEYCODE_BACK", "AKEYCODE_BACK"),
        ("KEYCODE_0", "AKEYCODE_0"),
        ("KEYCODE_9", "AKEYCODE_9"),
        ("KEYCODE_A", "AKEYCODE_A"),
        ("KEYCODE_Z", "AKEYCODE_Z"),
        ("KEYCODE_ENTER", "AKEYCODE_ENTER"),
        ("KEYCODE_DEL", "AKEYCODE_DEL"),
        ("KEYCODE_FORWARD_DEL", "AKEYCODE_FORWARD_DEL"),
        ("KEYCODE_SPACE", "AKEYCODE_SPACE"),
        ("KEYCODE_TAB", "AKEYCODE_TAB"),
        ("KEYCODE_ESCAPE", "AKEYCODE_ESCAPE"),
        ("KEYCODE_DPAD_UP", "AKEYCODE_DPAD_UP"),
        ("KEYCODE_DPAD_DOWN", "AKEYCODE_DPAD_DOWN"),
        ("KEYCODE_DPAD_LEFT", "AKEYCODE_DPAD_LEFT"),
        ("KEYCODE_DPAD_RIGHT", "AKEYCODE_DPAD_RIGHT"),
        ("KEYCODE_DPAD_CENTER", "AKEYCODE_DPAD_CENTER"),
        ("KEYCODE_VOLUME_UP", "AKEYCODE_VOLUME_UP"),
        ("KEYCODE_VOLUME_DOWN", "AKEYCODE_VOLUME_DOWN"),
        ("KEYCODE_VOLUME_MUTE", "AKEYCODE_VOLUME_MUTE"),
        ("KEYCODE_F1", "AKEYCODE_F1"),
        ("KEYCODE_F12", "AKEYCODE_F12"),
        ("KEYCODE_NUMPAD_0", "AKEYCODE_NUMPAD_0"),
        ("KEYCODE_NUMPAD_9", "AKEYCODE_NUMPAD_9"),
        ("KEYCODE_NUMPAD_ENTER", "AKEYCODE_NUMPAD_ENTER"),
        ("KEYCODE_BUTTON_A", "AKEYCODE_BUTTON_A"),
        ("KEYCODE_BUTTON_THUMBR", "AKEYCODE_BUTTON_THUMBR"),
    ]
    assert_lines = []
    for oh_name, and_name in checks:
        oh_val = oh_codes[oh_name]
        assert_lines.append(
            f'    if (mapOhKeyCodeToAndroid({oh_val}) != {and_name}) {{ std::fprintf(stderr, "mismatch {oh_name}\\n"); return 1; }}'
        )
    cpp = (
        aosp_hdr
        + "\n"
        + funcs
        + "\nint main() {\n"
        + "\n".join(assert_lines)
        + """
    if (mapOhKeyCodeToAndroid(999999) != -1) return 2;
    if (computeAndroidMetaState({}) != AMETA_NONE) return 3;
    int32_t meta = computeAndroidMetaState({2047, 2072, 2074});
    int32_t want = AMETA_SHIFT_ON | AMETA_SHIFT_LEFT_ON | AMETA_CTRL_ON | AMETA_CTRL_LEFT_ON | AMETA_CAPS_LOCK_ON;
    if (meta != want) return 4;
    std::printf("KEYMAP_PASS\\n");
    return 0;
}
"""
    )
    with tempfile.TemporaryDirectory(prefix="keymap-test-") as td:
        src_p = Path(td) / "keymap.cpp"
        bin_p = Path(td) / "keymap"
        src_p.write_text(cpp)
        c = subprocess.run([cxx, "-std=c++17", "-Wall", "-Werror", str(src_p), "-o", str(bin_p)], capture_output=True, text=True)
        assert c.returncode == 0, f"g++ failed:\n{c.stderr}"
        r = subprocess.run([str(bin_p)], capture_output=True, text=True)
        assert r.returncode == 0 and "KEYMAP_PASS" in r.stdout, f"keymap run failed rc={r.returncode}:\n{r.stderr}"
    print(f"  [3/10] oh_input_bridge keymap + metaState ({len(checks)} OH->Android checks): PASS")


def test_gms_publish_batch_and_modern_metadata():
    modern = (ROOT / "src/framework/app-bridge/package-manager/java/GmsModernMetadata.java").read_text()
    queries = (ROOT / "src/framework/app-bridge/package-manager/java/GmsPackageQueries.java").read_text()
    directory = (ROOT / "src/framework/app-bridge/package-manager/java/GmsProviderDirectory.java").read_text()
    ama = (ROOT / "src/framework/app-bridge/activity/java/ActivityManagerAdapter.java").read_text()

    # readPinnedForeign must keep full skipVerify=false + verifySigningMatchesIdentity
    m_pinned = re.search(r"static AndroidPackage readPinnedForeign\(.*?\n    \}", modern, re.S)
    assert m_pinned is not None
    assert "result, false);" in m_pinned.group(0), "readPinnedForeign must retain skipVerify=false"
    assert "verifySigningMatchesIdentity(" in m_pinned.group(0)

    # read() must skip full-APK SHA-256 re-hashing while retaining cert extraction + cluster stamp check
    m_read = re.search(r"static AndroidPackage read\(BmsInstallationIdentity identity,Runnable requireCurrent\).*?\n    \}", modern, re.S)
    assert m_read is not None
    assert "result,true);" in m_read.group(0), "read() must use skipVerify=true for BMS-committed bundles"
    assert "APK cluster changed during parse" in m_read.group(0)

    # GmsPackageQueries.View.requireEntryCurrent uses snapshot catalogue instead of O(N^2) current() IPC
    m_req = re.search(r"void requireEntryCurrent\(GmsBmsCatalogue\.Entry entry\).*?\n        \}", queries, re.S)
    assert m_req is not None
    req_code = re.sub(r"//.*", "", m_req.group(0))
    assert "GmsBmsCatalogue.Entry now=catalogue.get(" in req_code
    assert "GmsBmsCatalogue.current(" not in req_code

    # GmsProviderDirectory has batch publish + excludes GServices/Settings + ActivityManagerAdapter wires it
    assert "openPublishBatch(" in directory and "closePublishBatch(" in directory
    assert "GservicesProviderPolicy.GSERVICES.equals(a)" in directory
    assert "GmsProviderDirectory.openPublishBatch(auths)" in ama
    assert "GmsProviderDirectory.closePublishBatch()" in ama
    print("  [4/10] GmsModernMetadata/View/PublishBatch startup latency invariants: PASS")


def test_bms_catalogue_patch_no_map_copy():
    patch = (
        ROOT
        / "src/ohos_patches/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_mgr_host_impl.gms-m403-catalogue.cpp.patch"
    ).read_text()
    assert "+        const auto &callerInventory = lockedInfos;" in patch
    assert "+            const auto &inventory = lockedInfos;" in patch
    assert "+        const auto callerInventory = lockedInfos;" not in patch
    assert "+            const auto inventory = lockedInfos;" not in patch
    print("  [5/10] BMS catalogue patch avoids lockedInfos map deep-copies: PASS")


def test_read_manifest_full_version_uses_d2_cache():
    apr = (ROOT / "src/framework/app-bridge/package-manager/java/AndroidPackageResolver.java").read_text()
    m = re.search(
        r"private static PackageParser\.Package readManifest\(String bundle, String path, long version,\s*boolean verifySigning, boolean fullVersion\).*?\n    \}",
        apr,
        re.S,
    )
    assert m is not None, "readManifest(..., fullVersion) not found"
    body = m.group(0)
    assert "if (fullVersion)" in body
    assert "d2ManifestStamp(code)" in body
    assert "D2ManifestCache.racy(" in body
    assert "D2ManifestCache.get(cacheKey)" in body
    assert "cached.getLongVersionCode() == version" in body
    assert "D2ManifestCache.beginRecording()" in body
    assert "D2ManifestCache.put(cacheKey, parsed, rec.answers)" in body
    print("  [6/10] AndroidPackageResolver.readManifest(fullVersion=true) D2ManifestCache: PASS")


def test_admitted_package_info_and_provider_device_paths_hoist():
    apr = (ROOT / "src/framework/app-bridge/package-manager/java/AndroidPackageResolver.java").read_text()

    # 1. getAdmittedPackageInfo must use d2ReadManifest(identity.signerFingerprint) and must not mutate
    #    cached parsed.applicationInfo.uid or parsed.applicationInfo.enabled in place.
    m_adm = re.search(
        r"static PackageInfo getAdmittedPackageInfo\(.*?\n    \}",
        apr,
        re.S,
    )
    assert m_adm is not None, "getAdmittedPackageInfo not found"
    adm = m_adm.group(0)
    assert "d2ReadManifest(name, identity.codePath, record.versionCode(), true," in adm
    assert "identity.signerFingerprint)" in adm
    assert "sAdmittedLibsApplied" in adm
    assert "sAdmittedDevicePaths" in adm
    assert "identity.leaseIdentity()" in adm
    assert "parsed.applicationInfo.uid =" not in adm
    assert "parsed.applicationInfo.enabled =" not in adm
    assert "info.applicationInfo.uid = identity.uid;" in adm
    assert "info.applicationInfo.enabled = enabled;" in adm

    # 1b. D2ApkSet.snapshot must allow OHOS 7.0's /data and /data/app (1000:1000, non-world-writable)
    #     via isSystemDataAncestor while preserving strict INSTALLS_UID=3060 in installerControlled().
    m_d2apk = re.search(r"public static final class D2ApkSet implements AutoCloseable \{.*?\n    \}", apr, re.S)
    assert m_d2apk is not None, "D2ApkSet not found"
    d2apk = m_d2apk.group(0)
    assert "private static final int INSTALLS_UID = 3060;" in d2apk
    assert "isSystemDataAncestor(parent, stat)" in d2apk
    assert '"/data".equals(path) || "/data/app".equals(path)' in d2apk
    assert "stat.st_uid == 1000 && stat.st_gid == 1000" in d2apk
    assert "(stat.st_mode & 0002) == 0" in d2apk

    # 2. getProvidersForProcess must hoist DevicePaths/ApplicationInfo normalization once per package,
    #    avoiding O(N_providers) BMS IPCs (e.g., 49 providers x 283ms = 13.9s APP_FREEZE on GMS).
    m_prov = re.search(
        r"static List<ProviderInfo> getProvidersForProcess\(String pkgName, String processName, int flags,\s*PackageManagerAdapter\.PackageReadRoute route\).*?\n    \}",
        apr,
        re.S,
    )
    assert m_prov is not None, "getProvidersForProcess not found"
    prov = m_prov.group(0)
    assert "ApplicationInfo normalizedAppInfo = null;" in prov
    assert "if (normalizedAppInfo != null && pi.applicationInfo != null" in prov
    assert "normalizedAppInfo = pi.applicationInfo;" in prov
    m_norm = re.search(
        r"private static void normalize\(PackageInfo pi, PackageManagerAdapter\.PackageReadRoute route\).*?\n    \}",
        apr,
        re.S,
    )
    assert m_norm is not None, "normalize(PackageInfo) not found"
    assert "final ApplicationInfo sharedApp =" in m_norm.group(0)
    print("  [7/10] getAdmittedPackageInfo D2ManifestCache + getProvidersForProcess DevicePaths hoist: PASS")


def test_read_pinned_foreign_manifest_force_queryable():
    modern = (ROOT / "src/framework/app-bridge/package-manager/java/GmsModernMetadata.java").read_text()
    m_pinned = re.search(r"static AndroidPackage readPinnedForeign\(.*?\n    \}", modern, re.S)
    assert m_pinned is not None, "readPinnedForeign not found"
    body = re.sub(r"//.*", "", m_pinned.group(0))
    idx_fq = body.find("0x01010608")
    idx_set = body.find('"setForceQueryable"')
    idx_hide = body.find("parsing.hideAsParsed()")
    idx_sig = body.find("verifySigningMatchesIdentity(")
    assert idx_fq != -1 and idx_set != -1, "manifest forceQueryable (0x01010608) handling missing"
    assert idx_fq < idx_set < idx_hide < idx_sig, (
        "manifest forceQueryable must run before hideAsParsed() and verifySigningMatchesIdentity()"
    )
    assert body.find("apkClusterStamp(parseTarget)", idx_sig) != -1, (
        "post-parse TOCTOU apkClusterStamp check must remain after manifest forceQueryable + signing check"
    )
    assert 'Class.forName("android.content.res.XmlResourceParser")' in body, (
        "must reflect via public XmlResourceParser interface, not package-private XmlBlock$Parser"
    )
    print("  [8/10] GmsModernMetadata.readPinnedForeign <manifest android:forceQueryable=true>: PASS")


def test_gms_provider_directory_rc44_and_prewarm():
    gpd = (ROOT / "src/framework/app-bridge/package-manager/java/GmsProviderDirectory.java").read_text()
    assert "private static void prewarmCompleteView(GmsPackageQueries.View view)" in gpd
    assert "prewarmCompleteView(view);" in gpd
    m_res = re.search(r"private static Resolved resolveInternal\(.*?\n    \}", gpd, re.S)
    assert m_res is not None, "resolveInternal not found"
    res_body = m_res.group(0)
    assert "selected.identity.packageName.equals(r.identity.packageName)&&selected.identity.uid==r.identity.uid" in res_body, (
        "same-package/same-UID RC-44 duplicate authority must resolve to first enabled declaration"
    )
    assert 'throw new SecurityException("Provider authority collision");' in res_body, (
        "cross-package/cross-UID authority collision must still throw SecurityException"
    )
    m_batch = re.search(r"public static void openPublishBatch\(.*?\n    \}", gpd, re.S)
    assert m_batch is not None, "openPublishBatch not found"
    assert "selected.identity.packageName.equals(r.identity.packageName)" in m_batch.group(0)
    print("  [9/10] GmsProviderDirectory RC-44 same-pkg dedup + parallel prewarmCompleteView: PASS")


def test_hwui_hardware_bitmap_raster_fallback():
    patch = (
        ROOT / "src/aosp_patches/frameworks/base/libs/hwui/jni/android_graphics_HardwareRenderer.cpp.patch"
    ).read_text()
    assert "oh-adapter: createHardwareBitmapFromRenderNode using raster SkCanvas" in patch
    assert "Bitmap::allocateHeapBitmap(info)" in patch
    assert "skiapipeline::RenderNodeDrawable drawable(renderNode, &canvas, false);" in patch
    assert "if (ohBridge() != nullptr)" in patch
    print("  [10/12] libhwui createHardwareBitmapFromRenderNode raster fallback patch: PASS")


def test_oh_sensor_bridge_wire_abi(cxx):
    port_h = (ROOT / "src/framework/app-bridge/sensor/jni/oh_sensor_port.h").read_text()
    port_cpp = (ROOT / "src/framework/app-bridge/sensor/jni/oh_sensor_port.cpp").read_text()
    srv_cpp = (ROOT / "src/framework/app-bridge/sensor/jni/sensor_server_adapter.cpp").read_text()
    build_sh = (ROOT / "build/inner/app-bridge/compile_oh_bridge.sh").read_text()

    assert 'u"OHOS.Sensors.ISensorService"' in port_cpp
    assert "kSensorServiceAbilityId = 3601" in port_cpp
    assert "SOCK_SEQPACKET" in port_cpp
    assert "OhSensorEventConnection" in srv_cpp
    assert "BitTube::sendObjects" in srv_cpp
    assert 'SRCS+=("$SEN/jni/oh_sensor_port.cpp")' in build_sh

    # Compile and verify OhSensorData binary layout matches OH 7.0 SensorData (104 bytes).
    cpp = f"""
#include <cstddef>
#include <cstdint>
#include <cstdio>
{port_h.replace('#pragma once', '')}
int main() {{
    static_assert(sizeof(adapter::sensor::OhSensorData) == 104, "size");
    static_assert(offsetof(adapter::sensor::OhSensorData, timestamp) == 8, "ts");
    static_assert(offsetof(adapter::sensor::OhSensorData, data) == 24, "data");
    static_assert(offsetof(adapter::sensor::OhSensorData, dataLen) == 88, "dataLen");
    static_assert(offsetof(adapter::sensor::OhSensorData, deviceId) == 92, "deviceId");
    static_assert(offsetof(adapter::sensor::OhSensorData, sensorId) == 96, "sensorId");
    static_assert(offsetof(adapter::sensor::OhSensorData, location) == 100, "location");
    std::printf("SENSOR_ABI_PASS\\n");
    return 0;
}}
"""
    with tempfile.TemporaryDirectory(prefix="sensor-abi-") as td:
        src_p = Path(td) / "sensor_abi.cpp"
        bin_p = Path(td) / "sensor_abi"
        src_p.write_text(cpp)
        c = subprocess.run([cxx, "-std=c++17", "-Wall", "-Werror", str(src_p), "-o", str(bin_p)], capture_output=True, text=True)
        assert c.returncode == 0, f"sensor ABI compile failed:\n{c.stderr}"
        r = subprocess.run([str(bin_p)], capture_output=True, text=True)
        assert r.returncode == 0 and "SENSOR_ABI_PASS" in r.stdout
    print("  [11/12] OH SA 3601 SensorServerAdapter + 104B SensorData wire ABI: PASS")


def test_oh_audio_record_capture_bridge():
    port_h = (ROOT / "src/framework/app-bridge/audio/jni/oh_audio_port.h").read_text()
    cap_cpp = (ROOT / "src/framework/app-bridge/audio/jni/oh_audio_capturer_port.cpp").read_text()
    rec_cpp = (ROOT / "src/framework/app-bridge/audio/jni/oh_audio_record.cpp").read_text()
    af_cpp = (ROOT / "src/framework/app-bridge/audio/jni/audio_flinger_adapter.cpp").read_text()
    ap_cpp = (ROOT / "src/framework/app-bridge/audio/jni/audio_policy_service_adapter.cpp").read_text()
    build_sh = (ROOT / "build/inner/app-bridge/compile_oh_bridge.sh").read_text()

    assert "class OhCapturer" in port_h
    assert "IAudioStream::GetRecordStream" in cap_cpp
    assert "AudioRecordServerProxy" in rec_cpp
    assert "OhAudioRecord::Create(cfg)" in af_cpp
    assert "AudioOutputRegistry::kPrimaryInput" in af_cpp
    assert "AudioOutputRegistry::kPrimaryInput" in ap_cpp
    assert "AudioFlingerAdapter::getInputBufferSize" in af_cpp
    assert 'ALOGE_UNSUPPORTED_ONCE("getInputBufferSize")' not in af_cpp
    assert 'ALOGE_UNSUPPORTED_ONCE("createRecord")' not in af_cpp
    assert 'ALOGE_UNSUPPORTED_ONCE("getInputForAttr")' not in ap_cpp
    assert 'SRCS+=("$AUD/jni/oh_audio_record.cpp")' in build_sh
    assert 'SRCS+=("$AUD/jni/oh_audio_capturer_port.cpp")' in build_sh
    print("  [12/15] OH SA 3001 AudioRecord capture bridge (CapturerInClient + cblk): PASS")


def test_r4m_activity_manager_null_receiver_guards():
    am_java = (ROOT / "src/framework/app-bridge/activity/java/ActivityManagerAdapter.java").read_text()
    assert "Integer subscriptionId = (who != null) ? mReceiverToSubscription.get(who) : null;" in am_java
    assert "(receiverBinder != null)" in am_java
    assert "mReceiverToSubscription.get(who);" not in am_java
    print("  [13/15] ActivityManagerAdapter finishReceiver/unregisterReceiver null-key guards (Instagram/Threads): PASS")


def test_r4m_surfacecontrol_no_main_window_hijack():
    sc_cpp = (ROOT / "src/framework/app-bridge/surface/jni/surfacecontrol_bridge.cpp").read_text()
    assert "if (!sc->sessionAttached)" in sc_cpp
    assert "if (sc->layerKind == kLayerBlast) return 2;" in sc_cpp
    assert "o->sessionAttached && o->sessionId == sc->sessionId" in sc_cpp
    print("  [14/15] SurfaceControl oh_sc_window_target prevents unattached BLAST main-window hijack (TikTok): PASS")


def test_r4m_anw_consumer_usage_for_camera2():
    pm_h = (ROOT / "src/framework/app-bridge/surface/jni/pixel_format_mapper.h").read_text()
    anw_cpp = (ROOT / "src/framework/app-bridge/surface/jni/oh_anativewindow_bridge.cpp").read_text()
    assert "inline uint64_t ohToAndroidUsage(" in pm_h
    assert "case 10 /* NATIVE_WINDOW_CONSUMER_USAGE_BITS */:" in anw_cpp
    assert "case NATIVE_WINDOW_GET_CONSUMER_USAGE64: {" in anw_cpp
    assert "OH_OP_GET_USAGE" in anw_cpp
    print("  [15/19] ANativeWindow CONSUMER_USAGE64 + CONSUMER_USAGE_BITS for Camera2 SurfaceUtils: PASS")


def test_r4n_surfacecontrol_reparent_and_standalone_blast():
    sc_cpp = (ROOT / "src/framework/app-bridge/surface/jni/surfacecontrol_bridge.cpp").read_text()
    anw_cpp = (ROOT / "src/framework/app-bridge/surface/jni/oh_anativewindow_bridge.cpp").read_text()
    owner_cpp = (ROOT / "src/framework/app-bridge/surface/jni/oh_window_owner.cpp").read_text()
    assert '{ "nativeReparent", "(JJJ)V"' in sc_cpp
    assert '{ "nativeSetDefaultBufferSize", "(JII)V"' in sc_cpp
    assert '{ "nativeSetDestinationFrame", "(JJIIII)V"' in sc_cpp
    assert "int oh_sc_ensure_standalone_blast(" in sc_cpp
    assert "oh_sc_ensure_standalone_blast(" in anw_cpp
    assert "kAndroidYv12 = 0x32315659" in owner_cpp
    assert "convertYv12ToRgba(" in owner_cpp
    print("  [16/19] SurfaceControl reparent/standalone BLAST + OH_AnwCpu YV12 video blit: PASS")


def test_r4n_camera2_configure_streams_and_dataspace():
    cam_java = (ROOT / "src/framework/app-bridge/camera/java/CameraDeviceUserAdapter.java").read_text()
    anw_cpp = (ROOT / "src/framework/app-bridge/surface/jni/oh_anativewindow_bridge.cpp").read_text()
    assert "public android.hardware.camera2.utils.OutputAndInputStreamIds configureStreams(" in cam_java
    assert "beginConfigure();" in cam_java
    assert "multiResConcurrentReadersStartInfo" in cam_java
    assert "case 12 /* NATIVE_WINDOW_DEFAULT_DATASPACE */:" in anw_cpp
    print("  [17/19] CameraDeviceUserAdapter.configureStreams/CaptureResultExtras + ANW DEFAULT_DATASPACE: PASS")


def test_r4n_gms_d2_foreign_cache_and_provider_trim():
    apr = (ROOT / "src/framework/app-bridge/package-manager/java/AndroidPackageResolver.java").read_text()
    gpd = (ROOT / "src/framework/app-bridge/package-manager/java/GmsProviderDirectory.java").read_text()
    gmm = (ROOT / "src/framework/app-bridge/package-manager/java/GmsModernMetadata.java").read_text()
    gpq = (ROOT / "src/framework/app-bridge/package-manager/java/GmsPackageQueries.java").read_text()
    m_fc = re.search(r"private static ForeignCandidate parseAdmittedForeignCandidate\(.*?\n    \}", apr, re.S)
    assert m_fc is not None, "parseAdmittedForeignCandidate not found"
    fc_flat = " ".join(m_fc.group(0).split())
    assert "d2ReadManifest(identity.packageName, identity.codePath, before.versionCode(), true, identity.signerFingerprint)" in fc_flat
    assert "GmsModernMetadata.cachedVerifiedForeignSignerBytes(" in fc_flat
    assert "static byte[] cachedVerifiedForeignSignerBytes(" in gmm
    assert "gms-d2-core-prewarm-" in gpq
    assert "private static boolean authorityMatches(String rawAuthority, String target)" in gpd
    assert "part.trim()" in gpd
    assert "populateAdmittedCoreEntries(" in gpd
    print("  [18/19] GMS D2 parallel core prewarm + cachedVerifiedForeignSignerBytes + provider trim/batch: PASS")


def test_r4n_media_codec_sw_avc_encoder_and_hw_probe():
    mc_cpp = (ROOT / "src/framework/app-bridge/media/jni/oh_media_codec.cpp").read_text()
    enc_h = (ROOT / "src/framework/app-bridge/media/jni/oh_avc_encoder.h").read_text()
    enc_cpp = (ROOT / "src/framework/app-bridge/media/jni/oh_avc_encoder.cpp").read_text()
    build_sh = (ROOT / "build/inner/app-bridge/compile_oh_media_bridge.sh").read_text()
    assert "probeHardwareDecoderCreatable(" in mc_cpp
    assert 'GetCapabilityByCategory(mime, false, 1)' in mc_cpp
    assert '"c2.oh.avc.encoder"' in mc_cpp
    assert "matchSwVideoEncoder(" in mc_cpp
    assert "class AvcSoftEncoder" in enc_h
    assert "ih264e_api_function" in enc_cpp
    assert "libavcenc.a" in build_sh
    print("  [19/20] MediaCodec HW decoder probe/SW fallback + c2.oh.avc.encoder (libavcenc): PASS")


def test_r4o_same_app_multiprocess_binder_wiring():
    jni_cpp = (ROOT / "src/framework/app-bridge/activity/jni/same_app_subprocess_jni.cpp").read_text()
    bridge_cpp = (ROOT / "src/framework/app-bridge/core/jni/adapter_bridge.cpp").read_text()
    mgr_java = (ROOT / "src/framework/app-bridge/activity/java/SameAppSubProcessManager.java").read_text()
    ch_java = (ROOT / "src/framework/app-bridge/activity/java/SameAppBinderChannel.java").read_text()
    main_java = (ROOT / "src/framework/app-bridge/activity/java/SameAppSubProcessMain.java").read_text()
    am_java = (ROOT / "src/framework/app-bridge/activity/java/ActivityManagerAdapter.java").read_text()
    asb_java = (ROOT / "src/framework/app-bridge/activity/java/AppSchedulerBridge.java").read_text()
    cpr_java = (ROOT / "src/framework/app-bridge/contentprovider/java/ContentProviderRegistry.java").read_text()
    pci_cpp = (ROOT / "src/framework/app-bridge/package-manager/jni/package_cache_invalidator.cpp").read_text()
    assert "posix_spawn(" in jni_cpp
    assert "POSIX_SPAWN_SETSIGDEF" not in jni_cpp or "never POSIX_SPAWN_SETSIGDEF" in jni_cpp
    assert "PR_SET_PDEATHSIG" in jni_cpp
    assert 'std::getenv("WESTLAKE_SUBPROCESS") != nullptr' in pci_cpp
    assert "register_SameAppSubProcessManager" in bridge_cpp
    assert "static boolean admits(" in mgr_java
    assert "peer.uid == myUid && peer.pid == childPid" in mgr_java
    assert "FLAG_ISOLATED_PROCESS" in mgr_java
    assert "SameAppBinderProxy extends Binder" in ch_java
    assert "AppSchedulerBridge.bindSubProcessApplication(" in main_java
    assert "SameAppSubProcessManager.tryStartRemoteService(" in am_java
    assert "SameAppSubProcessManager.tryBindRemoteService(" in am_java
    assert "SameAppSubProcessManager.unbindRemoteService(" in am_java
    assert "SameAppSubProcessManager.appendPeerRunningAppProcesses(" in am_java
    assert "public static void bindSubProcessApplication(" in asb_java
    assert "public interface RemoteSameAppResolver" in cpr_java
    print("  [20/21] Same-APK multi-process spawn, SO_PEERCRED binder & provider wiring: PASS")


def test_r4p_gms_d2_startup_and_cache_fixes(javac: str, java: str):
    apr = (ROOT / "src/framework/app-bridge/package-manager/java/AndroidPackageResolver.java").read_text()
    gmm = (ROOT / "src/framework/app-bridge/package-manager/java/GmsModernMetadata.java").read_text()
    gpq = (ROOT / "src/framework/app-bridge/package-manager/java/GmsPackageQueries.java").read_text()
    gpd = (ROOT / "src/framework/app-bridge/package-manager/java/GmsProviderDirectory.java").read_text()

    # 1. AndroidPackageResolver caches admitted isolated splits keyed by epochs + canonicalDir + full cluster stamp
    assert "sAdmittedIsolatedSplits" in apr
    assert "applyAdmittedIsolatedSplits(" in apr
    assert 'String key = parseEpoch + "|" + isoEpoch + "|" + canonicalDir + "|" + clusterStamp;' in apr
    assert "if (s.failure == null)" in apr

    # 2. GmsPackageQueries uses PREWARMED_FOREIGN_CORES for opportunistic prewarm Loop 1 and visibleEntry() in loops
    assert "PREWARMED_FOREIGN_CORES" in gpq
    assert "private boolean visibleEntry(String name)" in gpq
    assert "for(String name:entries.keySet())if(visibleEntry(name))result.add(name);" in gpq

    # 3. GmsProviderDirectory + GmsM403Runtime verify own committed identity+enabled atomically
    #    before and after publishContentProviders batch with fail-closed rollback on failure
    gmr = (ROOT / "src/framework/app-bridge/core/java/GmsM403Runtime.java").read_text()
    ama = (ROOT / "src/framework/app-bridge/activity/java/ActivityManagerAdapter.java").read_text()
    assert "private static void requireOwnCommittedEnabled(BmsInstallationIdentity identity)" in gpd
    assert "requireOwnCommittedEnabled(view.self);" in gpd
    assert "public static void verifyPublishBatchCommit()" in gpd
    assert "requireOwnCommittedEnabled(batch.ownIdentity);" in gpd
    assert "boolean visibleInSnapshot(String name)" in gpq
    assert "public static void beginPublishBatch()" in gmr
    assert "public static void endPublishBatch(boolean verifyCurrent)" in gmr
    assert "GmsM403Runtime.beginPublishBatch();" in ama
    assert "GmsM403Runtime.endPublishBatch(true);" in ama
    assert "GmsProviderDirectory.verifyPublishBatchCommit();" in ama
    assert "ContentProviderRegistry.getInstance().removeProvider(a);" in ama

    # 3b. Pure file-stamp ZIP ABI cache in deriveAbiFromApk + legacy pre-SDK-35 GSF migrated provider handling
    assert "private static final ConcurrentHashMap<String, String> sApkZipAbiCache =" in apr
    assert 'apkPath + "|" + len + "|" + mtime + "|" + java.util.Arrays.toString(abis)' in apr
    assert "boolean legacyGsfMigratedProvider = android.os.Build.VERSION.SDK_INT >= 35" in gpd
    assert "gsfPin != null && gsfPin.equals(e.identity.signerFingerprint)" in gpd

    # 3c. BMS ReadStoredBundle fast linear top-level map stripper + live SQLite SHA-256 + DB/WAL/SHM stamp memo
    bds_patch = (
        ROOT
        / "src/ohos_patches/foundation/bundlemanager/bundle_framework/services/bundlemgr/include/bundle_data_storage.gms-m403-gsf-self.h.patch"
    ).read_text()
    assert "rdbDataManager_->QueryData(name, value)" in bds_patch
    assert "SHA256(reinterpret_cast<const unsigned char *>(value.data()), value.size(), digest.data())" in bds_patch
    assert "it->second.rawSize == value.size() && it->second.sha256 == digest" in bds_patch
    assert "std::memcmp(out.shmHdr.data(), out.shmHdr.data() + 48, 48) != 0" in bds_patch
    assert 'dbPath + ".adapter-restore-bound"' in bds_patch
    assert "if (!closedRoot) return false;" in bds_patch
    assert 'k == "baseAbilityInfos"' in bds_patch
    assert "json.is_discarded() || info.FromJson(json) != ERR_OK || info.GetBundleName() != name" in bds_patch

    # 3d. GmsManifestDirectory targetPkg filter + own-package action prefilter
    gmd = (ROOT / "src/framework/app-bridge/package-manager/java/GmsManifestDirectory.java").read_text()
    assert "if(targetPkg==null&&intent.getComponent()!=null)targetPkg=intent.getComponent().getPackageName();" in gmd
    assert 'throw new SecurityException("Receiver declaration/action not present");' in gmd

    # 4. Behavioral javac/java check of GmsModernMetadata Configuration cache-key sanitizer
    m_san = re.search(
        r'String cfgKey = String\.valueOf\(context\.getResources\(\)\.getConfiguration\(\)\);.*?cfgKey = cfgKey\.replaceAll\(" s\\\\\.\\\\d\+", ""\);',
        gmm,
        re.S,
    )
    assert m_san is not None, "GmsModernMetadata Configuration sanitizer not found"
    assert gmm.count('cfgKey.indexOf(" winConfig={")') == 2, (
        "Both readPinnedForeign() and read() must normalize volatile winConfig/seq fields"
    )
    snippet = m_san.group(0).replace("context.getResources().getConfiguration()", "cfg")
    driver = f"""
public class CfgKeyTest {{
    static String norm(Object cfg) {{
        {snippet}
        return cfgKey;
    }}
    public static void main(String[] args) {{
        String sys = "{{1.0 ?mcc?mnc [en_US] ldltr sw360dp w360dp h740dp 450dpi nrml long port finger -keyb/v/h -nav/h winConfig={{ mBounds=Rect(0, 0 - 0, 0) mAppBounds=null mMaxBounds=Rect(0, 0 - 0, 0) mWindowingMode=fullscreen}} as.2 s.1}}";
        String app = "{{1.0 ?mcc?mnc [en_US] ldltr sw360dp w360dp h740dp 450dpi nrml long port finger -keyb/v/h -nav/h winConfig={{ mBounds=Rect(0, 0 - 1080, 2340) mAppBounds=Rect(0, 80 - 1080, 2260) mMaxBounds=Rect(0, 0 - 1080, 2340) mWindowingMode=fullscreen}} as.2 s.7}}";
        String zh  = "{{1.0 ?mcc?mnc [zh_HK] ldltr sw360dp w360dp h740dp 450dpi nrml long port finger -keyb/v/h -nav/h winConfig={{ mBounds=Rect(0, 0 - 1080, 2340)}} as.2 s.7}}";
        String dpi = "{{1.0 ?mcc?mnc [en_US] ldltr sw360dp w360dp h740dp 420dpi nrml long port finger -keyb/v/h -nav/h winConfig={{ mBounds=Rect(0, 0 - 1080, 2340)}} as.2 s.7}}";
        if (!norm(sys).equals(norm(app))) throw new AssertionError("sys vs app mismatch: " + norm(sys) + " != " + norm(app));
        if (norm(sys).contains("winConfig") || norm(sys).contains("mBounds")) throw new AssertionError("winConfig leaked");
        if (norm(sys).equals(norm(zh))) throw new AssertionError("locale change collapsed");
        if (norm(sys).equals(norm(dpi))) throw new AssertionError("density change collapsed");
        if (!"cfg0".equals(norm("cfg0"))) throw new AssertionError("host test stub altered");
        System.out.println("CFG_KEY_PASS");
    }}
}}
"""
    with tempfile.TemporaryDirectory(prefix="cfg-key-") as td:
        p = Path(td) / "CfgKeyTest.java"
        p.write_text(driver)
        c = subprocess.run([javac, "--release", "17", str(p)], capture_output=True, text=True)
        assert c.returncode == 0, f"javac failed:\n{c.stderr}"
        r = subprocess.run([java, "-cp", td, "CfgKeyTest"], capture_output=True, text=True)
        assert r.returncode == 0 and "CFG_KEY_PASS" in r.stdout, f"run failed:\n{r.stderr}"
    # 5. ContextImpl redacted GMS placeholder fail-closed contract + GmsModernMetadata stamp-bound SigningDetails reuse
    ctx_patch = (
        ROOT / "src/aosp_patches/frameworks/base/core/java/android/app/ContextImpl.java.patch"
    ).read_text()
    for required in (
        "private boolean isRedactedGmsPlaceholder()",
        '|| !"com.google.android.gms".equals(ai.packageName)',
        'final String placeholder = "/nonexistent/redacted/com.google.android.gms";',
        '&& !new File("/nonexistent").exists();',
        "final boolean redactedPlaceholder = d2 && isRedactedGmsPlaceholder();",
        "if (d2 && !redactedPlaceholder) checkD2StorageOwner();",
        '&& !"/nonexistent/redacted/com.google.android.gms".equals(res.getPath())',
        "if (d2StorageEnabled() && isRedactedGmsPlaceholder()) {",
    ):
        assert required in ctx_patch, f"ContextImpl.java.patch missing {required}"
    # Verify checkD2StorageOwner() & checkD2StoragePath() remain completely unchanged for all real storage APIs
    assert "+    private void checkD2StorageOwner() {\n+        if (mPackageInfo != null && mPackageInfo.getApplicationInfo().uid != Process.myUid()) {" in ctx_patch
    assert "+            checkD2StoragePath(mPreferencesDir);" in ctx_patch
    assert "+            checkD2StoragePath(mFilesDir);" in ctx_patch
    assert "+            checkD2StoragePath(mCacheDir);" in ctx_patch
    assert "+            checkD2StoragePath(mDatabasesDir);" in ctx_patch
    # Verify GmsModernMetadata reuses cachedSigning ONLY on prefix+beforeStamp match and still runs verifySigningMatchesIdentity + post-parse stamp check
    assert "if (ent.getKey().startsWith(prefix) && beforeStamp.equals(ent.getValue().apkStamp())) {" in gmm
    assert "verifySigningMatchesIdentity(verifiedSigning, identity);" in gmm
    assert 'if (!beforeStamp.equals(apkClusterStamp(parseTarget))) throw new SecurityException("APK cluster changed during parse");' in gmm

    print("  [21/21] GMS D2 startup, ContextImpl redacted GMS placeholder, stamp-bound SigningDetails reuse & prewarm: PASS")


def main():
    javac = shutil.which("javac")
    java = shutil.which("java")
    cxx = shutil.which("g++") or shutil.which("c++")
    if not javac or not java or not cxx:
        hostreq.skip(NAME, "JDK and C++ compiler required")

    test_committed_installation_long_version_code()
    test_want_to_intent_set_data_and_type(javac, java)
    test_oh_input_bridge_keycodes(cxx)
    test_gms_publish_batch_and_modern_metadata()
    test_bms_catalogue_patch_no_map_copy()
    test_read_manifest_full_version_uses_d2_cache()
    test_admitted_package_info_and_provider_device_paths_hoist()
    test_read_pinned_foreign_manifest_force_queryable()
    test_gms_provider_directory_rc44_and_prewarm()
    test_hwui_hardware_bitmap_raster_fallback()
    test_oh_sensor_bridge_wire_abi(cxx)
    test_oh_audio_record_capture_bridge()
    test_r4m_activity_manager_null_receiver_guards()
    test_r4m_surfacecontrol_no_main_window_hijack()
    test_r4m_anw_consumer_usage_for_camera2()
    test_r4n_surfacecontrol_reparent_and_standalone_blast()
    test_r4n_camera2_configure_streams_and_dataspace()
    test_r4n_gms_d2_foreign_cache_and_provider_trim()
    test_r4n_media_codec_sw_avc_encoder_and_hw_probe()
    test_r4o_same_app_multiprocess_binder_wiring()
    test_r4p_gms_d2_startup_and_cache_fixes(javac, java)
    print(f"{NAME}: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
