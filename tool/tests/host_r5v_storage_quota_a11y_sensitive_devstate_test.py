#!/usr/bin/env python3
# host-suite: darwin-safe
"""Host mutation-tested verification suite for Round r5v fundamental platform fixes:

1. StorageQuotaLogic + StorageManagerAdapter ("mount"):
   - getPrimaryStorageUuid() -> null (UUID_PRIVATE_INTERNAL)
   - getCacheQuotaBytes(volumeUuid, uid): fail-closed own-UID check, internal-only UUID
     check (Parcel(FileNotFoundException)), AOSP DEFAULT_CACHE_QUOTA_BYTES (64 MiB)
   - getCacheSizeBytes(volumeUuid, uid): fail-closed own-UID check, real lstat walk with
     symlink non-descent, same-device boundary, hardlink/inode deduplication, st_blocks*512
   - getAllocatableBytes(volumeUuid, flags, pkg): fail-closed privileged flag check,
     internal-only UUID check, real usableSpace - min(5% total, 500 MiB)
   - allocateBytes(volumeUuid, bytes, flags, pkg): negative check, real allocatable check,
     throws Parcel(IOException) when bytes > allocatable

2. SensitiveContentProtectionLogic + SensitiveContentProtectionManagerAdapter
   ("sensitive_content_protection_service"):
   - non-null windowToken check, fail-closed caller package check, bounded token tracking,
     clear on false, once-per-process honest [PARTIAL] log

3. DeviceStateLogic + DeviceStateManagerAdapter ("device_state"):
   - single candybar DEFAULT state (id=0, name="DEFAULT"), non-null callback check with
     bounded registry, fail-closed CONTROL_DEVICE_STATE mutators

4. AccessibilityLogic + AccessibilityManagerAdapter ("accessibility"):
   - cross-user fail-closed guard (allows myUser, USER_CURRENT, USER_CURRENT_OR_SELF),
     addClient -> 0L (disabled accessibility), bounded client tracking + truthful removeClient,
     AOSP focus defaults (0xBF39B500, 4), UNDEFINED_WINDOW_ID (-1), 0L timeout, fail-closed
     systemOnly on all privileged mutators.

Run:
    python3 tool/tests/host_r5v_storage_quota_a11y_sensitive_devstate_test.py --selftest-mutations
"""
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]

FILES = {
    'quota_logic': 'src/framework/app-bridge/storage/java/StorageQuotaLogic.java',
    'storage_adapter': 'src/framework/app-bridge/storage/java/StorageManagerAdapter.java',
    'sensitive_logic': 'src/framework/app-bridge/window/java/SensitiveContentProtectionLogic.java',
    'sensitive_adapter': 'src/framework/app-bridge/window/java/SensitiveContentProtectionManagerAdapter.java',
    'devstate_logic': 'src/framework/app-bridge/window/java/DeviceStateLogic.java',
    'devstate_adapter': 'src/framework/app-bridge/window/java/DeviceStateManagerAdapter.java',
    'a11y_logic': 'src/framework/app-bridge/accessibility/java/AccessibilityLogic.java',
    'a11y_adapter': 'src/framework/app-bridge/accessibility/java/AccessibilityManagerAdapter.java',
    'oh_sm': 'src/framework/app-bridge/core/java/OHServiceManager.java',
}

STORAGE_HARNESS = r'''
package adapter.storage;

import java.io.FileNotFoundException;
import java.io.IOException;
import java.util.HashMap;
import java.util.Map;

public final class R5vStorageTest {
    static int passed = 0;
    static void check(boolean cond, String msg) {
        if (!cond) throw new AssertionError("FAIL: " + msg);
        passed++;
    }

    static final class FakeHost implements StorageQuotaLogic.Host {
        int myUid = 10123;
        String dataDir = "/data";
        long total = 100L * 1024 * 1024 * 1024; // 100 GiB -> 5% = 5 GiB, capped at 500 MiB
        long usable = 2L * 1024 * 1024 * 1024;  // 2 GiB
        String[] cacheRoots = new String[0];
        Map<String, StorageQuotaLogic.Stat> stats = new HashMap<>();
        Map<String, String[]> listings = new HashMap<>();
        int partialCount = 0;

        @Override public int callingUid() { return myUid; }
        @Override public String dataDirectory() { return dataDir; }
        @Override public long totalSpace(String path) { return total; }
        @Override public long usableSpace(String path) { return usable; }
        @Override public String[] ownCacheDirs() { return cacheRoots; }
        @Override public StorageQuotaLogic.Stat lstat(String path) { return stats.get(path); }
        @Override public String[] list(String path) { return listings.get(path); }
        @Override public SecurityException systemOnly(String m) { return new SecurityException("systemOnly:" + m); }
        @Override public void logPartial(String m) { partialCount++; }
    }

    public static void main(String[] args) {
        FakeHost host = new FakeHost();
        StorageQuotaLogic logic = new StorageQuotaLogic(host);

        // 1. Primary storage UUID is internal (null)
        check(logic.getPrimaryStorageUuid() == null, "primary storage uuid is null (internal)");

        // 2. getCacheQuotaBytes: self-UID + internal volume -> 64 MiB
        check(logic.getCacheQuotaBytes(null, 10123) == 64L * 1024 * 1024, "self quota == 64 MiB");

        // 3. getCacheQuotaBytes: cross-UID -> fail-closed SecurityException
        boolean threw = false;
        try {
            logic.getCacheQuotaBytes(null, 10999);
        } catch (SecurityException e) {
            threw = e.getMessage().contains("systemOnly:");
        }
        check(threw, "cross-UID getCacheQuotaBytes rejected with SecurityException");

        // 4. getCacheQuotaBytes: unknown volume UUID -> Parcel(FileNotFoundException)
        threw = false;
        try {
            logic.getCacheQuotaBytes("external-uuid-1234", 10123);
        } catch (StorageQuotaLogic.Parcel p) {
            threw = p.cause instanceof FileNotFoundException;
        }
        check(threw, "unknown UUID getCacheQuotaBytes throws FileNotFoundException");

        // 5. getCacheSizeBytes: cross-UID & unknown UUID fail closed
        threw = false;
        try { logic.getCacheSizeBytes(null, 10999); } catch (SecurityException e) { threw = true; }
        check(threw, "cross-UID getCacheSizeBytes rejected");
        threw = false;
        try { logic.getCacheSizeBytes("bad-uuid", 10123); } catch (StorageQuotaLogic.Parcel p) { threw = p.cause instanceof FileNotFoundException; }
        check(threw, "unknown UUID getCacheSizeBytes rejected");

        // 6. getCacheSizeBytes: real walk with symlink non-descent, cross-dev skip, hardlink dedup
        host.cacheRoots = new String[] { "/app/cache", "/app/code_cache" };
        host.stats.put("/app/cache", new StorageQuotaLogic.Stat(true, false, 8, 1, 10));
        host.listings.put("/app/cache", new String[] { "a.bin", "hardlink.bin", "link_dir", "other_mount", ".", ".." });
        host.stats.put("/app/cache/a.bin", new StorageQuotaLogic.Stat(false, false, 20, 1, 11));
        // hardlink shares same (dev=1, ino=11) -> must not be double-counted!
        host.stats.put("/app/cache/hardlink.bin", new StorageQuotaLogic.Stat(false, false, 20, 1, 11));
        // symlink directory: dir=true, symlink=true -> count link's 2 blocks only, NEVER descend into secret_file!
        host.stats.put("/app/cache/link_dir", new StorageQuotaLogic.Stat(true, true, 2, 1, 12));
        host.listings.put("/app/cache/link_dir", new String[] { "secret_file" });
        host.stats.put("/app/cache/link_dir/secret_file", new StorageQuotaLogic.Stat(false, false, 9999, 1, 99));
        // different filesystem dev=2 -> must be skipped completely!
        host.stats.put("/app/cache/other_mount", new StorageQuotaLogic.Stat(false, false, 500, 2, 13));
        // second root
        host.stats.put("/app/code_cache", new StorageQuotaLogic.Stat(true, false, 4, 1, 20));
        host.listings.put("/app/code_cache", new String[] { "shader.bin" });
        host.stats.put("/app/code_cache/shader.bin", new StorageQuotaLogic.Stat(false, false, 16, 1, 21));
        // Expected blocks: 8 + 20 + 2 + 4 + 16 = 50 blocks * 512 = 25600 bytes
        long cacheSize = logic.getCacheSizeBytes(null, 10123);
        check(cacheSize == 50L * 512L, "cache walk exact bytes (no symlink descent, no cross-dev, no hardlink dup): got " + cacheSize);

        // 7. getAllocatableBytes: usable - min(5% total, 500 MiB)
        long expectedAlloc = (2L * 1024 * 1024 * 1024) - (500L * 1024 * 1024);
        check(logic.getAllocatableBytes(null, 0, "com.test") == expectedAlloc, "allocatable with 500 MiB cap");

        // Small disk where 5% < 500 MiB: total = 4 GiB -> 5% = 204.8 MiB
        host.total = 4L * 1024 * 1024 * 1024;
        host.usable = 1L * 1024 * 1024 * 1024;
        long expectedSmall = host.usable - ((host.total * 5L) / 100L);
        check(logic.getAllocatableBytes(null, 0, "com.test") == expectedSmall, "allocatable with 5% reserve");

        // Low disk: usable < reserve -> clamped to 0, never negative
        host.usable = 10L * 1024 * 1024;
        check(logic.getAllocatableBytes(null, 0, "com.test") == 0L, "allocatable clamped to 0");

        // Privileged flags fail closed
        for (int flag : new int[] {
                StorageQuotaLogic.FLAG_ALLOCATE_AGGRESSIVE,
                StorageQuotaLogic.FLAG_ALLOCATE_DEFY_ALL_RESERVED,
                StorageQuotaLogic.FLAG_ALLOCATE_DEFY_HALF_RESERVED }) {
            threw = false;
            try { logic.getAllocatableBytes(null, flag, "com.test"); } catch (SecurityException e) { threw = true; }
            check(threw, "privileged allocate flag 0x" + Integer.toHexString(flag) + " rejected");
        }

        // Unknown volume UUID -> FileNotFoundException
        threw = false;
        try { logic.getAllocatableBytes("other-vol", 0, "com.test"); } catch (StorageQuotaLogic.Parcel p) { threw = p.cause instanceof FileNotFoundException; }
        check(threw, "unknown UUID getAllocatableBytes rejected");

        // 8. allocateBytes: negative rejected, within allocatable succeeds, exceeding throws IOException
        host.total = 100L * 1024 * 1024 * 1024;
        host.usable = 2L * 1024 * 1024 * 1024;
        threw = false;
        try { logic.allocateBytes(null, -1L, 0, "com.test"); } catch (IllegalArgumentException e) { threw = true; }
        check(threw, "negative allocateBytes throws IllegalArgumentException");

        logic.allocateBytes(null, 100L * 1024 * 1024, 0, "com.test");
        check(true, "allocateBytes within allocatable succeeds");

        threw = false;
        try {
            logic.allocateBytes(null, expectedAlloc + 1L, 0, "com.test");
        } catch (StorageQuotaLogic.Parcel p) {
            threw = p.cause instanceof IOException && p.cause.getMessage().contains("allocatable");
        }
        check(threw, "allocateBytes exceeding allocatable throws IOException");

        threw = false;
        try { logic.allocateBytes(null, 1024L, StorageQuotaLogic.FLAG_ALLOCATE_AGGRESSIVE, "com.test"); } catch (SecurityException e) { threw = true; }
        check(threw, "allocateBytes privileged flag rejected");

        System.out.println("STORAGE_OK passed=" + passed);
    }
}
'''

WINDOW_HARNESS = r'''
package adapter.window;

public final class R5vWindowTest {
    static int passed = 0;
    static void check(boolean cond, String msg) {
        if (!cond) throw new AssertionError("FAIL: " + msg);
        passed++;
    }

    public static void main(String[] args) {
        // --- SensitiveContentProtectionLogic ---
        final int[] partials = { 0 };
        SensitiveContentProtectionLogic scp = new SensitiveContentProtectionLogic(new SensitiveContentProtectionLogic.Host() {
            @Override public String callingPackageName() { return "com.example.app"; }
            @Override public SecurityException systemOnly(String m) { return new SecurityException("systemOnly:" + m); }
            @Override public void logPartial(String m) { partials[0]++; }
        });

        boolean threw = false;
        try { scp.setSensitiveContentProtection(null, "com.example.app", true); } catch (IllegalArgumentException e) { threw = true; }
        check(threw, "null windowToken rejected with IllegalArgumentException");

        Object tok = new Object();
        for (String badPkg : new String[] { null, "", "com.other.spoof" }) {
            threw = false;
            try { scp.setSensitiveContentProtection(tok, badPkg, true); } catch (SecurityException e) { threw = e.getMessage().contains("systemOnly:"); }
            check(threw, "cross-package/null packageName rejected: " + badPkg);
        }

        scp.setSensitiveContentProtection(tok, "com.example.app", true);
        check(scp.isWindowProtected(tok), "window marked protected");
        check(scp.trackedWindowCount() == 1, "tracked count == 1");
        check(partials[0] == 1, "partial logged once");

        // Second true logs partial only once
        Object tok2 = new Object();
        scp.setSensitiveContentProtection(tok2, "com.example.app", true);
        check(partials[0] == 1, "partial still logged once");

        // Setting false clears entry
        scp.setSensitiveContentProtection(tok, "com.example.app", false);
        check(!scp.isWindowProtected(tok), "window cleared on false");
        check(scp.trackedWindowCount() == 1, "tracked count decremented on false");

        // Bounded eviction at MAX_TRACKED_TOKENS
        for (int i = 0; i < SensitiveContentProtectionLogic.MAX_TRACKED_TOKENS + 50; i++) {
            scp.setSensitiveContentProtection(new Object(), "com.example.app", true);
        }
        check(scp.trackedWindowCount() == SensitiveContentProtectionLogic.MAX_TRACKED_TOKENS,
                "tracked tokens bounded at MAX_TRACKED_TOKENS");

        // --- DeviceStateLogic ---
        DeviceStateLogic dsl = new DeviceStateLogic(m -> new SecurityException("systemOnly:" + m));
        check(dsl.defaultIdentifier() == 0, "default device state identifier == 0");
        check("DEFAULT".equals(dsl.defaultName()), "default device state name == DEFAULT");

        threw = false;
        try { dsl.registerCallback(null); } catch (IllegalArgumentException e) { threw = true; }
        check(threw, "null DeviceState callback rejected");

        Object cb1 = new Object();
        dsl.registerCallback(cb1);
        dsl.registerCallback(cb1);
        check(dsl.callbackCount() == 1, "duplicate callback deduplicated");

        for (int i = 0; i < DeviceStateLogic.MAX_CALLBACKS + 20; i++) {
            dsl.registerCallback(new Object());
        }
        check(dsl.callbackCount() == DeviceStateLogic.MAX_CALLBACKS, "callbacks bounded");

        Runnable[] priv = new Runnable[] {
            dsl::requestState, dsl::cancelStateRequest,
            dsl::requestBaseStateOverride, dsl::cancelBaseStateOverride,
            dsl::onStateRequestOverlayDismissed
        };
        for (int i = 0; i < priv.length; i++) {
            threw = false;
            try { priv[i].run(); } catch (SecurityException e) { threw = e.getMessage().contains("systemOnly:"); }
            check(threw, "privileged device_state mutator #" + i + " fails closed");
        }

        System.out.println("WINDOW_OK passed=" + passed);
    }
}
'''

A11Y_HARNESS = r'''
package adapter.accessibility;

public final class R5vA11yTest {
    static int passed = 0;
    static void check(boolean cond, String msg) {
        if (!cond) throw new AssertionError("FAIL: " + msg);
        passed++;
    }

    public static void main(String[] args) {
        AccessibilityLogic a11y = new AccessibilityLogic(new AccessibilityLogic.Host() {
            @Override public int callingUserId() { return 0; }
            @Override public SecurityException systemOnly(String m) { return new SecurityException("systemOnly:" + m); }
        });

        // Allowed userIds: myUser (0), USER_CURRENT (-2), USER_CURRENT_OR_SELF (-3)
        check(a11y.resolveUserId("q", 0) == 0, "user 0 allowed");
        check(a11y.resolveUserId("q", AccessibilityLogic.USER_CURRENT) == 0, "USER_CURRENT allowed");
        check(a11y.resolveUserId("q", AccessibilityLogic.USER_CURRENT_OR_SELF) == 0, "USER_CURRENT_OR_SELF allowed");

        // Cross-user fails closed
        boolean threw = false;
        try { a11y.resolveUserId("q", 10); } catch (SecurityException e) { threw = e.getMessage().contains("systemOnly:"); }
        check(threw, "cross-user userId=10 rejected");

        // addClient returns 0L (accessibility disabled), tracks clients, removeClient truthful
        Object c1 = new Object();
        Object c2 = new Object();
        check(a11y.addClient(c1, 0) == 0L, "addClient returns 0L (disabled)");
        check(a11y.clientCount() == 1, "client tracked");
        check(!a11y.removeClient(c2, 0), "removeClient returns false for untracked client");
        check(a11y.removeClient(c1, 0), "removeClient returns true for tracked client");
        check(a11y.clientCount() == 0, "client removed");
        check(!a11y.removeClient(c1, 0), "second removeClient returns false");

        // Bounded clients
        for (int i = 0; i < AccessibilityLogic.MAX_CLIENTS + 20; i++) {
            a11y.addClient(new Object(), AccessibilityLogic.USER_CURRENT);
        }
        check(a11y.clientCount() == AccessibilityLogic.MAX_CLIENTS, "clients bounded at MAX_CLIENTS");

        // Cross-user on addClient/removeClient/interaction/captioning rejected
        threw = false;
        try { a11y.addClient(c1, 11); } catch (SecurityException e) { threw = true; }
        check(threw, "addClient cross-user rejected");
        threw = false;
        try { a11y.isSystemAudioCaptioningUiEnabled(11); } catch (SecurityException e) { threw = true; }
        check(threw, "captioning cross-user rejected");

        // Honest 0-service baseline answers
        check(a11y.addAccessibilityInteractionConnection(0) == -1, "interaction connection UNDEFINED_WINDOW_ID");
        check(a11y.getAccessibilityWindowId() == -1, "window id UNDEFINED_WINDOW_ID");
        check(a11y.getFocusColor() == 0xBF39B500, "AOSP default focus color");
        check(a11y.getFocusStrokeWidth() == 4, "AOSP default focus stroke width");
        check(a11y.getRecommendedTimeoutMillis() == 0L, "recommended timeout 0L");
        check(!a11y.isAudioDescriptionByDefaultEnabled(), "audio description disabled");
        check(!a11y.isSystemAudioCaptioningUiEnabled(0), "captioning UI disabled");

        System.out.println("A11Y_OK passed=" + passed);
    }
}
'''

WIRING_CHECKS = [
    ('oh_sm', 'case "accessibility":\n                return getAdapterBinder("adapter.accessibility.AccessibilityManagerAdapter");'),
    ('oh_sm', 'case "sensitive_content_protection_service":\n                return getAdapterBinder("adapter.window.SensitiveContentProtectionManagerAdapter");'),
    ('oh_sm', 'case "device_state":\n                return getAdapterBinder("adapter.window.DeviceStateManagerAdapter");'),
    ('storage_adapter', 'return mQuotaLogic.getPrimaryStorageUuid();'),
    ('storage_adapter', 'return mQuotaLogic.getCacheQuotaBytes(volumeUuid, uid);'),
    ('storage_adapter', 'return mQuotaLogic.getCacheSizeBytes(volumeUuid, uid);'),
    ('storage_adapter', 'return mQuotaLogic.getAllocatableBytes(volumeUuid, flags, callingPackage);'),
    ('storage_adapter', 'mQuotaLogic.allocateBytes(volumeUuid, bytes, flags, callingPackage);'),
    ('storage_adapter', 'throw new ParcelableException(p.cause);'),
    ('sensitive_adapter', 'extends ISensitiveContentProtectionManager.Stub'),
    ('sensitive_adapter', 'public static SensitiveContentProtectionManagerAdapter getInstance()'),
    ('devstate_adapter', 'extends IDeviceStateManager.Stub'),
    ('devstate_adapter', 'new DeviceState.Configuration.Builder('),
    ('devstate_adapter', 'public static DeviceStateManagerAdapter getInstance()'),
    ('a11y_adapter', 'extends IAccessibilityManager.Stub'),
    ('a11y_adapter', 'public static AccessibilityManagerAdapter getInstance()'),
    ('a11y_adapter', 'throw mLogic.systemOnly("registerUiTestAutomationService");'),
    ('a11y_adapter', 'throw mLogic.systemOnly("injectInputEventToInputFilter");'),
]

MUTATIONS = [
    ('M01-quota-allow-other-uid', 'quota_logic',
     'if (uid != mHost.callingUid()) {', 'if (false) {'),
    ('M02-quota-allow-unknown-uuid', 'quota_logic',
     'if (!isPrivateInternal(volumeUuid)) {', 'if (false) {'),
    ('M03-quota-zero-default', 'quota_logic',
     'return DEFAULT_CACHE_QUOTA_BYTES;', 'return 0L;'),
    ('M04-cache-size-follow-symlink', 'quota_logic',
     'if (st.dir && !st.symlink) {', 'if (st.dir) {'),
    ('M05-cache-size-ignore-dev', 'quota_logic',
     'if (st.dev != rootDev) continue;', 'if (false) continue;'),
    ('M06-allocatable-allow-aggressive-flag', 'quota_logic',
     'if ((flags & PRIVILEGED_ALLOCATE_FLAGS) != 0) {', 'if (false) {'),
    ('M07-allocatable-ignore-low-reserve', 'quota_logic',
     'return Math.max(0L, usable - lowReserve);', 'return Math.max(0L, usable);'),
    ('M08-allocate-allow-negative-bytes', 'quota_logic',
     'if (bytes < 0L) {', 'if (false) {'),
    ('M09-allocate-ignore-overflow', 'quota_logic',
     'if (bytes > allocatable) {', 'if (false) {'),
    ('M10-sensitive-allow-null-token', 'sensitive_logic',
     'if (windowToken == null) {', 'if (false) {'),
    ('M11-sensitive-allow-cross-pkg', 'sensitive_logic',
     '|| !callerPkg.equals(packageName)) {', ') {'),
    ('M12-sensitive-never-clear', 'sensitive_logic',
     'mProtectedWindows.remove(windowToken);', '// leaked'),
    ('M13-sensitive-unbounded-map', 'sensitive_logic',
     'return size() > MAX_TRACKED_TOKENS;', 'return false;'),
    ('M14-devstate-allow-null-callback', 'devstate_logic',
     'if (callback == null) {', 'if (false) {'),
    ('M15-devstate-wrong-default-id', 'devstate_logic',
     'return DEFAULT_STATE_IDENTIFIER;', 'return 1;'),
    ('M16-devstate-noop-request-state', 'devstate_logic',
     'throw mHost.systemOnly("requestState");', '// allowed'),
    ('M17-a11y-allow-cross-user', 'a11y_logic',
     'throw mHost.systemOnly(method + "(userId=" + userId + ")");', 'return userId;'),
    ('M18-a11y-enable-accessibility-flag', 'a11y_logic',
     'return 0L;\n    }\n\n    boolean removeClient', 'return 1L;\n    }\n\n    boolean removeClient'),
    ('M19-a11y-remove-returns-true-untracked', 'a11y_logic',
     'return mClients.remove(clientToken);', 'mClients.remove(clientToken); return true;'),
    ('M20-a11y-wrong-window-id', 'a11y_logic',
     'static final int UNDEFINED_WINDOW_ID = -1;', 'static final int UNDEFINED_WINDOW_ID = 0;'),
    ('M21-wiring-drop-accessibility-route', 'oh_sm',
     'case "accessibility":\n                return getAdapterBinder("adapter.accessibility.AccessibilityManagerAdapter");',
     '// dropped'),
    ('M22-wiring-storage-still-nyi', 'storage_adapter',
     'return mQuotaLogic.getCacheQuotaBytes(volumeUuid, uid);',
     'throw nyi("getCacheQuotaBytes");'),
]


def find_jdk():
    aosp = Path(os.environ.get('AOSP_ROOT', Path.home() / 'aosp'))
    java_home = os.environ.get('JAVA_HOME')
    archs = ('darwin-arm64', 'darwin-x86') if platform.system() == 'Darwin' else ('linux-x86',)
    candidates = [Path(java_home) / 'bin'] if java_home else []
    candidates += [aosp / 'prebuilts/jdk/jdk21' / arch / 'bin' for arch in archs]
    javac = shutil.which('javac')
    if javac:
        candidates.append(Path(javac).parent)
    for c in candidates:
        try:
            if all(subprocess.run([c / t, '-version'], capture_output=True).returncode == 0
                   for t in ('javac', 'java')):
                return c
        except OSError:
            continue
    return None


def run_suite(jdk, texts):
    fails = []
    checks = 0
    for key, needle in WIRING_CHECKS:
        checks += 1
        if needle not in texts[key]:
            fails.append(f'FAIL wiring {key}: missing {needle[:60]!r}')

    with tempfile.TemporaryDirectory() as td:
        work = Path(td)
        (work / 'adapter/storage').mkdir(parents=True)
        (work / 'adapter/window').mkdir(parents=True)
        (work / 'adapter/accessibility').mkdir(parents=True)

        (work / 'adapter/storage/StorageQuotaLogic.java').write_text(texts['quota_logic'])
        (work / 'adapter/storage/R5vStorageTest.java').write_text(STORAGE_HARNESS)
        (work / 'adapter/window/SensitiveContentProtectionLogic.java').write_text(texts['sensitive_logic'])
        (work / 'adapter/window/DeviceStateLogic.java').write_text(texts['devstate_logic'])
        (work / 'adapter/window/R5vWindowTest.java').write_text(WINDOW_HARNESS)
        (work / 'adapter/accessibility/AccessibilityLogic.java').write_text(texts['a11y_logic'])
        (work / 'adapter/accessibility/R5vA11yTest.java').write_text(A11Y_HARNESS)

        srcs = sorted(str(p) for p in work.rglob('*.java'))
        c = subprocess.run([jdk / 'javac', '-d', work, *srcs], capture_output=True, text=True)
        if c.returncode != 0:
            return [f'FAIL javac: {c.stderr.strip()}'], checks

        for cls, tag in [
            ('adapter.storage.R5vStorageTest', 'STORAGE_OK'),
            ('adapter.window.R5vWindowTest', 'WINDOW_OK'),
            ('adapter.accessibility.R5vA11yTest', 'A11Y_OK'),
        ]:
            r = subprocess.run([jdk / 'java', '-cp', work, cls], capture_output=True, text=True)
            if r.returncode != 0 or tag not in r.stdout:
                fails.append(f'FAIL {cls}: rc={r.returncode} stderr={r.stderr.strip()[:200]}')
            else:
                for tok in r.stdout.split():
                    if tok.startswith('passed='):
                        checks += int(tok.split('=', 1)[1])
    return fails, checks


def main():
    jdk = find_jdk()
    if jdk is None:
        print('FAIL: no working JDK found')
        return 1
    texts = {k: (ROOT / rel).read_text() for k, rel in FILES.items()}
    fails, checks = run_suite(jdk, texts)
    if fails:
        for f in fails:
            print(f)
        print(f'passed={checks} failed={len(fails)}')
        return 1
    print(f'passed={checks} failed=0')

    if '--selftest-mutations' in sys.argv:
        killed = 0
        for label, key, old, new in MUTATIONS:
            if texts[key].count(old) != 1:
                print(f'MUTATION BADPAT {label} (count={texts[key].count(old)})')
                continue
            mut = dict(texts)
            mut[key] = texts[key].replace(old, new, 1)
            mfails, _ = run_suite(jdk, mut)
            ok = len(mfails) > 0 and not any(f.startswith('FAIL javac:') for f in mfails)
            killed += int(ok)
            print(f'MUTATION {"KILLED" if ok else "SURVIVED"} {label}')
        print(f'mutations: {killed}/{len(MUTATIONS)} killed')
        if killed != len(MUTATIONS):
            return 1
    print('host_r5v_storage_quota_a11y_sensitive_devstate_test: PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())
