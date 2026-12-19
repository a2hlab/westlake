#!/usr/bin/env python3
"""Host test of the storage stats service (adapter.storage.StorageStatsLogic), R-ADP-082.

StorageStatsLogic has no Android types: its platform side is the Host interface, replaced here by a fake with the
caller (uid / user), the GET_USAGE_STATS app-op mode (and whether it was noted or checked), granted permissions
(enforce throws as Context.enforceCallingOrSelfPermission does), application info, a virtual file tree whose nodes
carry st_blocks / st_dev / st_size and symlinks, space figures, system properties and the by-data-type flag.

The checks are AOSP 17 StorageStatsService semantics for an ordinary app on a device with only the private internal
volume and no installd (frameworks/base android-17.0.0_r1: services/usage/java/com/android/server/usage/
StorageStatsService.java, core/java/android/os/storage/StorageManager.java, core/java/android/os/FileUtils.java,
core/java/android/app/AppOpsManager.java; frameworks/native cmds/installd/InstalldNativeService.cpp getAppSize /
collectManualStats and utils.cpp calculate_tree_size / is_valid_filename):
  - checkStatsPermission (ALLOWED / DEFAULT + PACKAGE_USAGE_STATS / other modes, MODE_ERRORED thrown by the app-op
    call itself; noteOp when enforcing, checkOp when an app asks about itself), INTERACT_ACROSS_USERS;
  - volumes: getTotalBytes (roundStorageSize of /data + /system), getFreeBytes (/data usable space), the exceptions
    for every other uuid, isQuotaSupported / isReservedSupported, getCacheBytes / getCacheQuotaBytes;
  - an app's own size, every path rule of installd's manual walk (st_blocks * 512, the "." node, cache /
    code_cache counted as data and cache, the legacy lib symlink, symlinks not followed, FTS_XDEV, the external
    root inside the CE directory counted once, CE == DE once, a non-null uuid counting code only, a malformed uuid,
    a baked-in system app's code), translate, the by-data-type flag, the shared-uid paths;
  - user-level / other-app / cache / ART / crate queries: AOSP's checks, then IOException / the AOSP exception;
  - the once-per-process [PARTIAL] line.

Source audit of StorageStatsAdapter / OHServiceManager (they need the real framework, so the jar build compiles them):
every AOSP 17 IStorageStatsManager method (14) is overridden and delegates; the Host implementation facts; the
"storagestats" route.  AOSP pins, when the AOSP 17 tree is present: the AIDL method list, the constants
StorageStatsLogic mirrors, and the AOSP code facts it reproduces.

--selftest-mutations applies MUTATIONS one at a time to a copy of the sources; each must make this test fail.
JDK: hostreq.jdk_bin -- JAVA_HOME, else the first JDK that runs here (T121); none: SKIP rc 77.
Run: python3 tool/tests/host_storagestats_test.py [--selftest-mutations]
"""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
LOGIC = 'src/framework/app-bridge/storage/java/StorageStatsLogic.java'
ADAPTER = 'src/framework/app-bridge/storage/java/StorageStatsAdapter.java'
SM = 'src/framework/app-bridge/core/java/OHServiceManager.java'


sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq  # noqa: E402


def jdk_bin():
    return hostreq.jdk_bin('host_storagestats_test.py')   # a JDK that runs here, else SKIP (T121)


def aosp_root():
    for p in (os.environ.get('AOSP_ROOT'), str(Path.home() / 'aosp'),
              str(Path.home() / 'aosp'), '~/aosp',
              '~/aosp'):
        if p and (Path(p) / 'frameworks/base/core/java/android/app/usage/IStorageStatsManager.aidl').exists():
            return Path(p)
    return None


# Nothing runs before the Logic call in a routed method, so no line is claimed ahead of its checks.
ROUTED_ONLY = r'^\{\s*try \{\s*'
CATCH = r'\s*\}\s*catch \(StorageStatsLogic\.Parcel p\) \{\s*throw parcelable\(p\);'
# AOSP 17 IStorageStatsManager: method -> regex its StorageStatsAdapter body must match.
AIDL = {
    'isQuotaSupported': r'return mLogic\.isQuotaSupported\(volumeUuid, callingPackage\);',
    'isReservedSupported': r'return mLogic\.isReservedSupported\(volumeUuid, callingPackage\);',
    # [ROUTED] helpers wrap the Logic's answer, so a thrown denial or Parcel writes no line.
    'getTotalBytes': ROUTED_ONLY + r'return routedBytes\(ROUTED_TOTAL, mLogic\.getTotalBytes\(volumeUuid, callingPackage\)\);' + CATCH,
    'getFreeBytes': ROUTED_ONLY + r'return routedBytes\(ROUTED_FREE, mLogic\.getFreeBytes\(volumeUuid, callingPackage\)\);' + CATCH,
    'getCacheBytes': r'return mLogic\.getCacheBytes\(volumeUuid, callingPackage\);' + CATCH,
    'getCacheQuotaBytes': r'return mLogic\.getCacheQuotaBytes\(volumeUuid, uid, callingPackage\);',
    'queryStatsForPackage': ROUTED_ONLY + r'return routedStats\(ROUTED_STATS_PACKAGE,\s*toStats\(mLogic\.queryStatsForPackage\(volumeUuid, packageName, userId, callingPackage\)\)\);' + CATCH,
    'queryArtManagedStats': r'return toStats\(mLogic\.queryArtManagedStats\(packageName, userId, uid\)\);' + CATCH,
    'queryStatsForUid': ROUTED_ONLY + r'return routedStats\(ROUTED_STATS_UID, toStats\(mLogic\.queryStatsForUid\(volumeUuid, uid, callingPackage\)\)\);' + CATCH,
    'queryStatsForUser': r'return toStats\(mLogic\.queryStatsForUser\(volumeUuid, userId, callingPackage\)\);' + CATCH,
    'queryExternalStatsForUser': r'mLogic\.queryExternalStatsForUser\(volumeUuid, userId, callingPackage\);' + CATCH,
    'queryCratesForPackage': r'mLogic\.queryCratesForPackage\(volumeUuid, packageName, userId, callingPackage\);' + CATCH,
    'queryCratesForUid': r'mLogic\.queryCratesForUid\(volumeUuid, uid, callingPackage\);' + CATCH,
    'queryCratesForUser': r'mLogic\.queryCratesForUser\(volumeUuid, userId, callingPackage\);' + CATCH,
}

HOST = [
    ('[ROUTED] keys, one per method', r'ROUTED_TOTAL =\s*AdapterLog\.routedKey\("storagestats", "getTotalBytes", "DEFAULT"\);\s*'
     r'private static final AdapterLog\.RoutedKey ROUTED_FREE =\s*AdapterLog\.routedKey\("storagestats", "getFreeBytes", "DEFAULT"\);\s*'
     r'private static final AdapterLog\.RoutedKey ROUTED_STATS_PACKAGE =\s*AdapterLog\.routedKey\("storagestats", "queryStatsForPackage", "DEFAULT"\);\s*'
     r'private static final AdapterLog\.RoutedKey ROUTED_STATS_UID =\s*AdapterLog\.routedKey\("storagestats", "queryStatsForUid", "DEFAULT"\);'),
    ('[ROUTED] bytes: the returned value, first sample only',
     r'private static long routedBytes\(AdapterLog\.RoutedKey key, long bytes\) \{\s*AdapterLog\.Routed ev = AdapterLog\.routedFirst\(key\);\s*'
     r'if \(ev != null\) ev\.num\(AdapterLog\.RoutedField\.RESULT, bytes\)\.emit\(\);\s*return bytes;\s*\}'),
    ('[ROUTED] stats: null or STORAGE_STATS, first sample only',
     r'private static StorageStats routedStats\(AdapterLog\.RoutedKey key, StorageStats stats\) \{\s*AdapterLog\.Routed ev = AdapterLog\.routedFirst\(key\);\s*'
     r'if \(ev != null\) \{\s*if \(stats == null\) ev\.isNull\(AdapterLog\.RoutedField\.RESULT\);\s*'
     r'else ev\.token\(AdapterLog\.RoutedField\.RESULT, "STORAGE_STATS"\);\s*ev\.emit\(\);\s*\}\s*return stats;\s*\}'),
    ('caller = this process', r'return Process\.myUid\(\);.*return UserHandle\.getUserId\(Process\.myUid\(\)\);'),
    ('monotonic clock for the measurement log', r'public long nanoTime\(\) \{\s*return System\.nanoTime\(\);'),
    ('GET_USAGE_STATS noted / checked', r'ops\.noteOpNoThrow\(AppOpsManager\.OPSTR_GET_USAGE_STATS, uid, packageName, null, null\)\s*: ops\.unsafeCheckOpNoThrow\(AppOpsManager\.OPSTR_GET_USAGE_STATS, uid, packageName\)'),
    ('permission = checkCallingOrSelfPermission', r'checkCallingOrSelfPermission\(permission\) == PackageManager\.PERMISSION_GRANTED'),
    ('enforce = enforceCallingOrSelfPermission', r'ctx\.enforceCallingOrSelfPermission\(permission, message\);'),
    ('application info as AOSP asks for it', r'getApplicationInfoAsUser\(packageName,\s*PackageManager\.MATCH_UNINSTALLED_PACKAGES, userId\)'),
    ('application info fields', r'new StorageStatsLogic\.AppInfo\(ai\.uid, ai\.getCodePath\(\), ai\.sourceDir, ce,\s*ai\.deviceProtectedDataDir, ai\.isSystemApp\(\), ai\.isUpdatedSystemApp\(\)\)'),
    ('CE dir = credentialProtectedDataDir', r'ai\.credentialProtectedDataDir != null \? ai\.credentialProtectedDataDir : ai\.dataDir'),
    ('data / root directories from Environment', r'Environment\.getDataDirectory\(\)\.getPath\(\).*Environment\.getRootDirectory\(\)\.getPath\(\)'),
    ('space from File', r'new File\(path\)\.getTotalSpace\(\).*new File\(path\)\.getUsableSpace\(\)'),
    ('external root = primary StorageVolume directory', r'sm\.getPrimaryStorageVolume\(\).*v\.getDirectory\(\)'),
    ('lstat, not stat', r'Os\.lstat\(path\).*OsConstants\.S_ISDIR\(s\.st_mode\), OsConstants\.S_ISLNK\(s\.st_mode\),\s*s\.st_blocks, s\.st_dev, s\.st_ino, s\.st_size'),
    ('system properties', r'SystemProperties\.getBoolean\(key, def\)'),
    ('by-data-type flag through its jarjar name (BootFlags)', r'return BootFlags\.getAppBytesByDataTypeApi\(\);'),
    ('NameNotFound rewrapped', r'new ParcelableException\(new PackageManager\.NameNotFoundException\(p\.notFoundPackage\)\)'),
    ('other failures rewrapped', r'return new ParcelableException\(p\.cause\);'),
    ('every StorageStats field copied', r'r\.packageName = s\.packageName;\s*r\.userHandle = s\.userHandle;\s*r\.uid = s\.uid;\s*r\.codeBytes = s\.codeBytes;\s*r\.dataBytes = s\.dataBytes;\s*r\.cacheBytes = s\.cacheBytes;\s*r\.apkBytes = s\.apkBytes;\s*r\.libBytes = s\.libBytes;\s*r\.dmBytes = s\.dmBytes;\s*r\.dexoptBytes = s\.dexoptBytes;\s*r\.curProfBytes = s\.curProfBytes;\s*r\.refProfBytes = s\.refProfBytes;\s*r\.externalCacheBytes = s\.externalCacheBytes;'),
    ('[PARTIAL] prefix', r'AdapterLog\.w\(TAG, "\[PARTIAL\] " \+ message\);'),
    ('package context before the Application', r'ActivityThread\.currentApplication\(\).*sys\.createPackageContext\(pkg, 0\)'),
]

# What AppOpsManagerAdapter.gate answers this service's GET_USAGE_STATS check for an ordinary app (repo sources): the op's
# permission PACKAGE_USAGE_STATS has no OH counterpart (synthesized ohos.permission.android.*), the caller's own uid
# resolves to the process's own token, and a denied token check is MODE_IGNORED -- a denial, not MODE_ERRORED.
PLATFORM = [
    ('appops: op -> permission -> OH permissions', 'src/framework/app-bridge/appops/java/AppOpsManagerAdapter.java',
     r'androidPerm = AppOpsManager\.opToPermission\(code\);[\s\S]*PermissionMapper\.mapToOHAll\(androidPerm\)'),
    ('appops: OH PERMISSION_DENIED -> MODE_IGNORED', 'src/framework/app-bridge/appops/java/AppOpsManagerAdapter.java',
     r'if \(r == OH_PERMISSION_DENIED\) return MODE_IGNORED;'),
    ('PermissionMapper: an unmapped android.permission.X -> ohos.permission.android.X',
     'src/framework/app-bridge/package-manager/java/PermissionMapper.java',
     r'return OH_ANDROID_PREFIX \+ androidPermission\.substring\(ANDROID_PREFIX\.length\(\)\);'),
    ('native: the process\'s own uid -> its own token', 'src/framework/app-bridge/appops/jni/oh_access_token_client.cpp',
     r'if \(uid <= 0 \|\| uid == static_cast<int>\(::getuid\(\)\)\) \{\s*return static_cast<AccessTokenID>\(GetSelfTokenID\(\)\);'),
]
PLATFORM_ABSENT = [
    ('PermissionMapper: no explicit PACKAGE_USAGE_STATS mapping', 'src/framework/app-bridge/package-manager/java/PermissionMapper.java',
     r'PACKAGE_USAGE_STATS'),
]
# OH 7.0.0.39: for an app's (HAP) token, VerifyAccessToken answers PERMISSION_DENIED for a name that is not a defined
# permission (TransferPermissionToOpcode fails).
OH_PIN = ('base/security/access_token/services/accesstokenmanager/main/cpp/src/permission/permission_data_brief.cpp',
          r'(int32_t PermissionDataBrief::VerifyPermissionStatus\(AccessTokenID tokenID, const std::string& permission\)[\s\S]{0,250}if \(!TransferPermissionToOpcode\(permission, opCode\)\) \{[^\n]*\n[^\n]*\n\s*return PERMISSION_DENIED;)')


def oh_root():
    for p in (os.environ.get('OH_ROOT'), str(Path.home() / 'oh'), '~/oh'):
        if p and (Path(p) / OH_PIN[0]).exists():
            return Path(p)
    return None


SVC = 'services/usage/java/com/android/server/usage/StorageStatsService.java'
PINS = {
    'PROP_STORAGE_CRATES': (SVC, r'String PROP_STORAGE_CRATES = "([^"]+)"'),
    'PROP_HAS_RESERVED': ('core/java/android/os/storage/StorageManager.java', r'String PROP_HAS_RESERVED = "([^"]+)"'),
    'UUID_PRIMARY_PHYSICAL': ('core/java/android/os/storage/StorageManager.java', r'String UUID_PRIMARY_PHYSICAL = "([^"]+)"'),
    'MODE_ALLOWED': ('core/java/android/app/AppOpsManager.java', r'int MODE_ALLOWED = (\d+);'),
    'MODE_ERRORED': ('core/java/android/app/AppOpsManager.java', r'int MODE_ERRORED = (\d+);'),
    'MODE_DEFAULT': ('core/java/android/app/AppOpsManager.java', r'int MODE_DEFAULT = (\d+);'),
    'TAG': (SVC, r'String TAG = "([^"]+)"'),
}
DERIVED = [
    ('DEFAULT_QUOTA = 64 MiB', SVC, r'DEFAULT_QUOTA = DataUnit\.MEBIBYTES\.toBytes\((64)\);', 'DEFAULT_QUOTA', lambda v: '64L * 1024 * 1024'),
    ('512 GB threshold', SVC, r'roundedUserspaceBytes <= DataUnit\.GIGABYTES\.toBytes\((512)\)', 'GB_512', lambda v: '512L * 1000 * 1000 * 1000'),
    ('UUID_PRIVATE_INTERNAL is null', 'core/java/android/os/storage/StorageManager.java', r'String UUID_PRIVATE_INTERNAL = (null);', None, None),
    ('primary size = /data + /system rounded', 'core/java/android/os/storage/StorageManager.java',
     r'(return FileUtils\.roundStorageSize\(Environment\.getDataDirectory\(\)\.getTotalSpace\(\)\s*\+ Environment\.getRootDirectory\(\)\.getTotalSpace\(\)\);)', None, None),
    ('free bytes without quota = usable space', SVC, r'(\} else \{\s*freeBytes = path\.getUsableSpace\(\);)', None, None),
    ('total bytes for another uuid', SVC, r'(new IOException\("Failed to find storage device for UUID " \+ volumeUuid\))', None, None),
    ('free bytes for another uuid', 'core/java/android/os/storage/StorageManager.java', r'(throw new FileNotFoundException\("Failed to find a storage device for " \+ volumeUuid\);)', None, None),
    ('stats permission messages', SVC, r'("Caller does not have " \+ Manifest\.permission\.PACKAGE_USAGE_STATS[\s\S]{0,200}"Package " \+ callingPackage \+ " from UID " \+ callingUid\s*\+ " blocked by mode " \+ mode;)', None, None),
    ('app-op SecurityException text', 'core/java/android/app/AppOpsManager.java', r'(return packageName \+ " from uid " \+ uid \+ " not allowed to perform " \+\s*sAppOpInfos\[op\]\.simpleName;)', None, None),
    ('crates disabled', SVC, r'(throw new IllegalStateException\("Storage Crate feature is disabled\."\);)', None, None),
    ('translate', SVC, r'(res\.codeBytes = stats\.codeSize \+ stats\.externalCodeSize;\s*res\.dataBytes = stats\.dataSize \+ stats\.externalDataSize;\s*res\.cacheBytes = stats\.cacheSize \+ stats\.externalCacheSize;)', None, None),
    ('by data type: .apk, .dm, lib/', SVC, r'(stats\.apkSize \+= getFileBytesInDir\(srcDir, "\.apk"\);\s*stats\.dmSize \+= getFileBytesInDir\(srcDir, "\.dm"\);\s*stats\.libSize \+= getDirBytes\(new File\(sourceDirName \+ "/lib/"\)\);)', None, None),
    ('roundStorageSize', 'core/java/android/os/FileUtils.java', r'(while \(\(val \* pow\) < size\) \{\s*val <<= 1;\s*if \(val > 512\) \{\s*val = 1;\s*pow \*= 1000;)', None, None),
    ('manual stats: cache / code_cache, lib symlink', 'native', r'(if \(!strcmp\(name, "cache"\) \|\| !strcmp\(name, "code_cache"\)\) \{\s*stats->cacheSize \+= size;[\s\S]{0,200}if \(de->d_type == DT_LNK && !strcmp\(name, "lib"\)\) \{\s*continue;)', None, None),
    ('tree size: FTS_PHYSICAL | FTS_XDEV, st_blocks * 512', 'native-utils', r'(FTS_PHYSICAL \| FTS_NOCHDIR \| FTS_XDEV[\s\S]{0,1500}matchedSize \+= \(p->fts_statp->st_blocks \* 512\);)', None, None),
    ('a public API reaches queryArtManagedStats: StorageStats.getAppBytesByDataType (DEXOPT / profile types)',
     'core/java/android/app/usage/StorageStats.java',
     r'(case APP_DATA_TYPE_FILE_TYPE_DEXOPT_ARTIFACT: return getDexoptBytes\(\);[\s\S]*storageStatsManagerService\.queryArtManagedStats\(packageName, userHandle, uid\);\s*dexoptBytes = newStats\.dexoptBytes;)', None, None),
    ('malformed uuid message', 'native', r'(StringPrintf\("UUID %s is malformed", uuid->c_str\(\)\))', None, None),
]


def logic_constant(src, name):
    m = re.search(r'static final (?:int|long|String) %s = ([^;]+);' % name, src)
    if not m:
        return None
    v = m.group(1).strip()
    v = re.sub(r'\s*//.*$', '', v)
    return v[1:-1] if v.startswith('"') else v


def pins(root):
    aosp = aosp_root()
    if aosp is None:
        return ['SKIP AOSP pins: no AOSP 17 tree (set AOSP_ROOT)'], 0
    out, n = [], 0
    fb = aosp / 'frameworks/base'
    files = {'native': aosp / 'frameworks/native/cmds/installd/InstalldNativeService.cpp',
             'native-utils': aosp / 'frameworks/native/cmds/installd/utils.cpp'}
    src = (root / LOGIC).read_text()
    for name, (rel, pat) in PINS.items():
        n += 1
        m = re.search(pat, (fb / rel).read_text(errors='replace'))
        ours = logic_constant(src, name)
        if not m:
            out.append('FAIL pin %s: not found in AOSP %s' % (name, rel))
        elif ours != m.group(1):
            out.append('FAIL pin %s: StorageStatsLogic %r != AOSP %r' % (name, ours, m.group(1)))
    for what, rel, pat, const, fn in DERIVED:
        n += 1
        path = files.get(rel, fb / rel)
        m = re.search(pat, path.read_text(errors='replace'))
        if not m:
            out.append('FAIL pin %s: not found in AOSP %s' % (what, rel))
        elif const and logic_constant(src, const) != fn(m.group(1)):
            out.append('FAIL pin %s: StorageStatsLogic %r' % (what, logic_constant(src, const)))
    oh = oh_root()
    if oh is not None:
        n += 1
        if not re.search(OH_PIN[1], (oh / OH_PIN[0]).read_text(errors='replace')):
            out.append('FAIL pin OH: undefined permission -> PERMISSION_DENIED not found in %s' % OH_PIN[0])
    n += 1
    aidl = (fb / 'core/java/android/app/usage/IStorageStatsManager.aidl').read_text()
    body = re.sub(r'/\*.*?\*/|//[^\n]*', '', aidl[aidl.index('interface IStorageStatsManager'):], flags=re.S)
    names = set(re.findall(r'\b([a-zA-Z0-9]+)\(', body))
    if names != set(AIDL):
        out.append('FAIL pin AIDL: AOSP-only %s, test-only %s' % (sorted(names - set(AIDL)), sorted(set(AIDL) - names)))
    return out, n


def body_of(src, name):
    m = re.search(r'public [^\n;{]*\b%s\(' % re.escape(name), src)
    if not m:
        return None
    i = src.index('{', m.end())
    depth = 0
    for j in range(i, len(src)):
        depth += {'{': 1, '}': -1}.get(src[j], 0)
        if depth == 0:
            return src[i:j + 1]
    return None


def audit(root):
    out = []
    src = (root / ADAPTER).read_text()
    for name, pat in AIDL.items():
        body = body_of(src, name)
        if body is None:
            out.append('FAIL adapter: %s not overridden' % name)
        elif not re.search(pat, body, re.S):
            out.append('FAIL adapter %s: body does not match %s' % (name, pat))
    for what, pat in HOST:
        if not re.search(pat, src, re.S):
            out.append('FAIL adapter host: %s' % what)
    if 'extends IStorageStatsManager.Stub implements IStorageStatsManager' not in src:
        out.append('FAIL adapter: must extend IStorageStatsManager.Stub')
    for what, rel, pat in PLATFORM:
        if not re.search(pat, (root / rel).read_text(errors='replace')):
            out.append('FAIL adapter platform: %s' % what)
    for what, rel, pat in PLATFORM_ABSENT:
        if re.search(pat, (root / rel).read_text(errors='replace')):
            out.append('FAIL adapter platform: %s' % what)
    sm = (root / SM).read_text()
    if not re.search(r'case "storagestats":\s*return getAdapterBinder\("adapter\.storage\.StorageStatsAdapter"\);', sm):
        out.append('FAIL OHServiceManager: "storagestats" not routed to StorageStatsAdapter')
    return out


TEST = r'''
package adapter.storage;

import java.io.FileNotFoundException;
import java.io.IOException;
import java.util.*;

public final class StorageStatsHostTest {
    static int passed, failed;

    static void check(boolean ok, String what) {
        if (ok) passed++; else { failed++; System.out.println("FAIL " + what); }
    }

    interface Body { Object run() throws Exception; }

    static Throwable thrown(Body b) {
        try { b.run(); return null; } catch (Throwable t) { return t; }
    }

    static void expect(Class<? extends Throwable> type, String msgPart, String what, Body b) {
        Throwable t = thrown(b);
        check(t != null && type.isInstance(t) && (msgPart == null || String.valueOf(t.getMessage()).contains(msgPart)),
                what + ": got " + t);
    }

    /** A ParcelableException whose cause is of the given type and message. */
    static void expectParcel(Class<? extends Exception> cause, String msgPart, String what, Body b) {
        Throwable t = thrown(b);
        boolean ok = t instanceof StorageStatsLogic.Parcel && ((StorageStatsLogic.Parcel) t).cause != null
                && cause.isInstance(((StorageStatsLogic.Parcel) t).cause)
                && (msgPart == null || String.valueOf(((StorageStatsLogic.Parcel) t).cause.getMessage()).contains(msgPart));
        check(ok, what + ": got " + t + (t instanceof StorageStatsLogic.Parcel ? " / " + ((StorageStatsLogic.Parcel) t).cause : ""));
    }

    static long nextIno = 100;

    static final class Node {
        final boolean dir, symlink; final long blocks, dev, ino, length;
        Node(boolean dir, boolean symlink, long blocks, long dev, long length) {
            this.dir = dir; this.symlink = symlink; this.blocks = blocks; this.dev = dev; this.length = length;
            this.ino = nextIno++;
        }
    }

    static final class FakeHost implements StorageStatsLogic.Host {
        int uid = 20010130;
        int mode = 3;                       // MODE_DEFAULT
        final List<String> opCalls = new ArrayList<>();
        final Set<String> perms = new HashSet<>();
        final Map<String, StorageStatsLogic.AppInfo> apps = new HashMap<>();
        final Map<Integer, String[]> uidPackages = new HashMap<>();
        final TreeMap<String, Node> fs = new TreeMap<>();
        final Map<String, Boolean> props = new HashMap<>();
        boolean byType = false;
        String extRoot;
        long dataTotal = 100_000_000_000L, systemTotal = 3_000_000_000L, dataUsable = 41_000_000_000L;
        final List<String> partials = new ArrayList<>();
        final List<String> logs = new ArrayList<>();
        final List<String> enforced = new ArrayList<>();
        // another path string for the same node (a bind / sandbox path, or a loop back to an ancestor)
        final Map<String, String> aliases = new HashMap<>();
        int deepN = -1;                     // "/deep(/a){0..deepN}": a generated chain of directories
        long clock;

        public int callingUid() { return uid; }
        public int callingUserId() { return uid / 100000; }
        public long nanoTime() { return clock += 3_000_000; }
        String resolve(String p) {
            for (int i = 0; i < 64; i++) {
                boolean changed = false;
                for (Map.Entry<String, String> e : aliases.entrySet()) {
                    String a = e.getKey();
                    if (p.equals(a) || p.startsWith(a + "/")) { p = e.getValue() + p.substring(a.length()); changed = true; break; }
                }
                if (!changed) break;
            }
            return p;
        }
        int deepDepth(String p) {
            if (deepN < 0 || !(p.equals("/deep") || p.startsWith("/deep/"))) return -1;
            String rest = p.substring(5);
            if (rest.length() % 2 != 0) return -1;
            for (int i = 0; i < rest.length(); i += 2) if (rest.charAt(i) != '/' || rest.charAt(i + 1) != 'a') return -1;
            int d = rest.length() / 2;
            return d <= deepN ? d : -1;
        }
        public int usageStatsOpMode(boolean note, int u, String pkg) { opCalls.add((note ? "note:" : "check:") + u + ":" + pkg); return mode; }
        public boolean hasPermission(String p) { return perms.contains(p); }
        public void enforcePermission(String p, String m) {
            enforced.add(p);
            if (!perms.contains(p)) throw new SecurityException(m + ": Neither user " + uid + " nor current process has " + p + ".");
        }
        public StorageStatsLogic.AppInfo applicationInfo(String pkg, int user) { return pkg == null ? null : apps.get(pkg + "@" + user); }
        public String[] packagesForUid(int u) { return uidPackages.get(u); }
        public String dataDirectory() { return "/data"; }
        public String rootDirectory() { return "/system"; }
        public long totalSpace(String p) { return p.equals("/data") ? dataTotal : p.equals("/system") ? systemTotal : -1; }
        public long usableSpace(String p) { return p.equals("/data") ? dataUsable : -1; }
        public String externalRoot() { return extRoot; }
        public boolean systemPropertyBoolean(String k, boolean d) { return props.getOrDefault(k, d); }
        public boolean flag(String n) { if (!n.equals("get_app_bytes_by_data_type_api")) throw new IllegalArgumentException(n); return byType; }
        public StorageStatsLogic.Stat lstat(String p) {
            int d = deepDepth(p);
            if (d >= 0) return new StorageStatsLogic.Stat(true, false, 1, 1, 1_000_000 + d, 4096);
            Node n = fs.get(resolve(p));
            return n == null ? null : new StorageStatsLogic.Stat(n.dir, n.symlink, n.blocks, n.dev, n.ino, n.length);
        }
        public String[] list(String p) {
            int d = deepDepth(p);
            if (d >= 0) return d < deepN ? new String[] {"a"} : new String[0];
            p = resolve(p);
            Node n = fs.get(p);
            if (n == null || !n.dir || n.symlink) return null;
            List<String> out = new ArrayList<>();
            String prefix = p + "/";
            for (String k : fs.tailMap(prefix).keySet()) {
                if (!k.startsWith(prefix)) break;
                String rest = k.substring(prefix.length());
                if (!rest.contains("/")) out.add(rest);
            }
            for (String a : aliases.keySet()) {
                int slash = a.lastIndexOf('/');
                if (slash > 0 && a.substring(0, slash).equals(p)) out.add(a.substring(slash + 1));
            }
            return out.toArray(new String[0]);
        }
        public void log(String m) { logs.add(m); }
        public void logPartial(String m) { partials.add(m); }

        void dir(String p, long blocks) { fs.put(p, new Node(true, false, blocks, 1, 4096)); }
        void dir(String p, long blocks, long dev) { fs.put(p, new Node(true, false, blocks, dev, 4096)); }
        void file(String p, long blocks, long length) { fs.put(p, new Node(false, false, blocks, 1, length)); }
        void link(String p, long blocks) { fs.put(p, new Node(false, true, blocks, 1, 10)); }
    }

    static final String PKG = "com.app";
    static final String CODE = "/data/app/~~x/com.app-1";
    static final String CE = "/data/app/el2/100/base/com.app";
    static final String DE = "/data/user_de/200/com.app";
    static final String EXT = CE + "/ext";

    /** The app's tree; every expected figure below is the sum of these st_blocks * 512. */
    static FakeHost appHost() {
        FakeHost h = new FakeHost();
        h.apps.put(PKG + "@200", new StorageStatsLogic.AppInfo(h.uid, CODE, CODE + "/base.apk", CE, DE, false, false));
        h.uidPackages.put(h.uid, new String[] {PKG});
        h.dir(CODE, 8);
        h.file(CODE + "/base.apk", 2000, 1_000_000);
        h.file(CODE + "/split_config.arm64_v8a.apk", 100, 50_000);
        h.file(CODE + "/base.dm", 10, 4_000);
        h.dir(CODE + "/lib", 8);
        h.dir(CODE + "/lib/arm64", 8);
        h.file(CODE + "/lib/arm64/libx.so", 40, 20_000);
        h.dir(CODE + "/oat", 8);
        h.file(CODE + "/oat/base.odex", 300, 150_000);
        h.link(CODE + "/self", 1);
        // CODE tree: 8+2000+100+10+8+8+40+8+300+1 = 2483 blocks
        h.dir(CE, 8);
        h.dir(CE + "/files", 8);
        h.file(CE + "/files/f.txt", 16, 8000);
        h.dir(CE + "/cache", 8);
        h.file(CE + "/cache/c", 32, 16000);
        h.dir(CE + "/code_cache", 8);
        h.file(CE + "/code_cache/cc", 4, 2000);
        h.link(CE + "/lib", 2);                    // legacy lib symlink: not the app's
        h.link(CE + "/sl", 2);                     // any other symlink: its own blocks, not followed
        h.dir(CE + "/mnt", 8, 2);                  // another filesystem: node counted, not descended (FTS_XDEV)
        h.file(CE + "/mnt/big", 1000, 512000);
        h.dir(CE + "/files/nested", 8, 1);
        // CE (ext excluded), collectManualStats: "."8 + files(8+16+8) + cache(8+32) + code_cache(8+4) + sl 2
        // + mnt(8+1000: calculate_tree_size runs with the child as its root, so XDEV is relative to the child)
        // = 1102 data; cache 52
        h.dir(EXT, 8);
        h.dir(EXT + "/Android", 8);
        h.dir(EXT + "/Android/data", 8);
        h.dir(EXT + "/Android/data/" + PKG, 8);
        h.dir(EXT + "/Android/data/" + PKG + "/files", 8);
        h.file(EXT + "/Android/data/" + PKG + "/files/x", 16, 8000);
        h.dir(EXT + "/Android/data/" + PKG + "/cache", 8);
        h.file(EXT + "/Android/data/" + PKG + "/cache/y", 8, 4000);
        h.dir(EXT + "/Android/media", 8);
        h.dir(EXT + "/Android/media/" + PKG, 8);
        h.file(EXT + "/Android/media/" + PKG + "/m", 24, 12000);
        h.dir(EXT + "/Android/obb", 8);
        h.dir(EXT + "/Android/obb/" + PKG, 8);
        h.file(EXT + "/Android/obb/" + PKG + "/o.obb", 400, 200000);
        // ext data: "."8 + files(8+16) + cache(8+8) = 48 (cache 16); media 8+24 = 32; obb 8+400 = 408
        h.dir(DE, 8);
        h.dir(DE + "/shared_prefs", 8);
        h.file(DE + "/shared_prefs/p", 4, 2000);
        // DE: 8 + 8 + 4 = 20
        h.extRoot = EXT;
        return h;
    }

    static final long B = 512;
    static final long CODE_BYTES = 2483 * B;
    static final long CE_DATA = 1102 * B, CE_CACHE = 52 * B, DE_DATA = 20 * B;
    static final long EXT_DATA = 48 * B, EXT_CACHE = 16 * B, MEDIA = 32 * B, OBB = 408 * B;

    public static void main(String[] a) throws Exception {
        permissions();
        volumes();
        ownSize();
        pathRules();
        traversal();
        others();
        crates();
        System.out.println("passed=" + passed + " failed=" + failed);
        System.exit(failed == 0 ? 0 : 1);
    }

    static void permissions() {
        FakeHost h = appHost();
        StorageStatsLogic l = new StorageStatsLogic(h);
        check(l.checkStatsPermission(h.uid, PKG, true) != null
                && l.checkStatsPermission(h.uid, PKG, true).equals("Caller does not have android.permission.PACKAGE_USAGE_STATS; callingPackage=com.app, callingUid=20010130"),
                "MODE_DEFAULT without PACKAGE_USAGE_STATS: AOSP message");
        h.perms.add("android.permission.PACKAGE_USAGE_STATS");
        check(l.checkStatsPermission(h.uid, PKG, true) == null, "MODE_DEFAULT with PACKAGE_USAGE_STATS allowed");
        h.perms.clear();
        h.mode = 0;
        check(l.checkStatsPermission(h.uid, PKG, true) == null, "MODE_ALLOWED allowed");
        h.mode = 1;
        h.perms.add("android.permission.PACKAGE_USAGE_STATS");
        check("Package com.app from UID 20010130 blocked by mode 1".equals(l.checkStatsPermission(h.uid, PKG, true)), "MODE_IGNORED blocks even with the permission");
        h.mode = 2;
        expect(SecurityException.class, "com.app from uid 20010130 not allowed to perform GET_USAGE_STATS", "MODE_ERRORED thrown by the app-op call",
                () -> l.checkStatsPermission(h.uid, PKG, false));
        h.mode = 3;
        h.perms.clear();
        h.opCalls.clear();
        expect(SecurityException.class, "Caller does not have", "getCacheQuotaBytes enforces", () -> l.getCacheQuotaBytes(null, h.uid, PKG));
        check(h.opCalls.equals(Arrays.asList("note:20010130:com.app")), "enforcing notes the op: " + h.opCalls);
        h.opCalls.clear();
        noThrow(() -> l.queryStatsForPackage(null, PKG, 200, PKG));
        check(h.opCalls.equals(Arrays.asList("check:20010130:com.app", "check:20010130:com.app")),
                "asking about itself only checks the op (queryStatsForPackage, then queryStatsForUid), never notes: " + h.opCalls);
        // What AppOpsManagerAdapter.gate answers an ordinary app here (synthesized ohos.permission.android.
        // PACKAGE_USAGE_STATS, undefined in OH -> PERMISSION_DENIED -> MODE_IGNORED): a denial, ignored for itself.
        h.mode = 1;
        h.logs.clear();
        StorageStatsLogic.Stats self = l.queryStatsForPackage(null, PKG, 200, PKG);
        check(self != null && self.packageName.equals(PKG) && self.dataBytes > 0, "self query with MODE_IGNORED: answered");
        check(h.logs.stream().filter(m -> m.equals("GET_USAGE_STATS checked for uid 20010130: mode 1 -> no stats permission (Package com.app from UID 20010130 blocked by mode 1)")).count() == 1,
                "the board-check line: the op mode and outcome of a self query, once per process: " + h.logs);
        noThrow(() -> l.queryStatsForUid(null, h.uid, PKG));
        h.mode = 2;
        expect(SecurityException.class, "not allowed to perform GET_USAGE_STATS", "even a self query: checkOp throws on MODE_ERRORED (AOSP AppOpsManager.checkOp)",
                () -> l.queryStatsForPackage(null, PKG, 200, PKG));
        h.apps.put("com.other@200", new StorageStatsLogic.AppInfo(20010200, "/data/app/o", "/data/app/o/base.apk", "/x", "/y", false, false));
        h.uidPackages.put(20010200, new String[] {"com.other"});
        expect(SecurityException.class, "not allowed to perform GET_USAGE_STATS", "another app with MODE_ERRORED: noteOp throws (enforce path)",
                () -> l.queryStatsForPackage(null, "com.other", 200, PKG));
        h.mode = 3;
        expect(SecurityException.class, "android.permission.INTERACT_ACROSS_USERS", "another user needs INTERACT_ACROSS_USERS",
                () -> l.queryStatsForPackage(null, PKG, 0, PKG));
        check(h.enforced.contains("android.permission.INTERACT_ACROSS_USERS"), "INTERACT_ACROSS_USERS enforced");
    }

    static void noThrow(Body b) {
        Throwable t = thrown(b);
        check(t == null, "no exception: " + t);
    }

    static void volumes() {
        FakeHost h = appHost();
        StorageStatsLogic l = new StorageStatsLogic(h);
        check(!l.isQuotaSupported(null, PKG), "isQuotaSupported false (no installd)");
        check(!l.isReservedSupported(null, PKG), "isReservedSupported: vold.has_reserved default false");
        h.props.put("vold.has_reserved", true);
        check(l.isReservedSupported(null, PKG), "isReservedSupported: vold.has_reserved true");
        check(!l.isReservedSupported("1234-ABCD", PKG), "isReservedSupported for another volume false");
        check(l.getTotalBytes(null, PKG) == 128_000_000_000L, "total = roundStorageSize(/data + /system): " + l.getTotalBytes(null, PKG));
        h.dataTotal = 60_000_000_000L; h.systemTotal = 3_000_000_000L;
        check(l.getTotalBytes(null, PKG) == 64_000_000_000L, "total rounds to the next power of two: " + l.getTotalBytes(null, PKG));
        h.dataTotal = 63_000_000_000L; h.systemTotal = 2_000_000_000L;
        check(l.getTotalBytes(null, PKG) == 128_000_000_000L, "/system counts: /data 63 GB alone rounds to 64 GB, /data + /system to 128 GB: " + l.getTotalBytes(null, PKG));
        expectParcel(IOException.class, "Failed to find storage device for UUID 1234-ABCD", "total for another uuid", () -> l.getTotalBytes("1234-ABCD", PKG));
        h.partials.clear();
        h.dataTotal = 998_000_000_000L; h.systemTotal = 4_000_000_000L;
        check(l.getTotalBytes(null, PKG) == 1_000_000_000_000L, "above 512 GB: block device size (data fs) rounded when within 3 GB: " + l.getTotalBytes(null, PKG));
        h.dataTotal = 990_000_000_000L;
        check(l.getTotalBytes(null, PKG) == 990_000_000_000L, "above 512 GB: block device size as is when more than 3 GB below the rounding: " + l.getTotalBytes(null, PKG));
        check(h.partials.stream().filter(m -> m.contains("above 512 GB")).count() == 1, "above 512 GB: [PARTIAL] once: " + h.partials);
        h.dataTotal = 100_000_000_000L; h.systemTotal = 3_000_000_000L;
        check(l.getFreeBytes(null, PKG) == 41_000_000_000L, "free = /data usable space");
        expectParcel(FileNotFoundException.class, "Failed to find a storage device for primary_physical", "free for primary_physical",
                () -> l.getFreeBytes("primary_physical", PKG));
        expectParcel(FileNotFoundException.class, "Failed to find a storage device for 1234-ABCD", "free for another uuid", () -> l.getFreeBytes("1234-ABCD", PKG));
        check(StorageStatsLogic.roundStorageSize(0) == 1 && StorageStatsLogic.roundStorageSize(3) == 4
                && StorageStatsLogic.roundStorageSize(600) == 1000 && StorageStatsLogic.roundStorageSize(7_500_000_000L) == 8_000_000_000L
                && StorageStatsLogic.roundStorageSize(513) == 1000 && StorageStatsLogic.roundStorageSize(512) == 512,
                "FileUtils.roundStorageSize");
        expect(SecurityException.class, "PACKAGE_USAGE_STATS", "getCacheBytes enforces", () -> l.getCacheBytes(null, PKG));
        h.perms.add("android.permission.PACKAGE_USAGE_STATS");
        expectParcel(IOException.class, "getCacheBytes", "getCacheBytes with permission: user totals not measurable", () -> l.getCacheBytes(null, PKG));
        check(l.getCacheQuotaBytes(null, h.uid, PKG) == 64L * 1024 * 1024, "getCacheQuotaBytes: DEFAULT_QUOTA");
    }

    static void ownSize() {
        FakeHost h = appHost();
        StorageStatsLogic l = new StorageStatsLogic(h);
        StorageStatsLogic.Stats s = l.queryStatsForPackage(null, PKG, 200, PKG);
        check(s.packageName.equals(PKG) && s.userHandle == 200 && s.uid == h.uid, "identity fields: " + s.packageName + " " + s.userHandle + " " + s.uid);
        check(s.codeBytes == CODE_BYTES + OBB, "codeBytes = code tree + obb: " + s.codeBytes + " != " + (CODE_BYTES + OBB));
        check(s.dataBytes == CE_DATA + DE_DATA + EXT_DATA + MEDIA, "dataBytes = CE + DE + ext data + media: " + s.dataBytes + " != " + (CE_DATA + DE_DATA + EXT_DATA + MEDIA));
        check(s.cacheBytes == CE_CACHE + EXT_CACHE, "cacheBytes = CE cache + ext cache: " + s.cacheBytes);
        check(s.externalCacheBytes == EXT_CACHE, "externalCacheBytes: " + s.externalCacheBytes);
        check(s.apkBytes == 0 && s.libBytes == 0 && s.dmBytes == 0, "by-data-type off: no apk / lib / dm bytes");
        check(s.dexoptBytes == 0 && s.curProfBytes == 0 && s.refProfBytes == 0, "no ART / profile figures");
        h.byType = true;
        s = l.queryStatsForUid(null, h.uid, PKG);
        check(s.apkBytes == 1_050_000, "by-data-type: .apk lengths in the source dir: " + s.apkBytes);
        check(s.dmBytes == 4_000, "by-data-type: .dm lengths: " + s.dmBytes);
        check(s.libBytes == 20_000, "by-data-type: lib/ file lengths: " + s.libBytes);
        check(s.uid == h.uid && s.userHandle == 200 && s.packageName == null, "queryStatsForUid identity fields");
        check(!h.partials.isEmpty() && h.partials.get(0).contains("no installd"), "[PARTIAL] logged");
        int n = h.partials.size();
        l.queryStatsForUid(null, h.uid, PKG);
        l.getFreeBytes(null, PKG);
        check(h.partials.size() == n, "[PARTIAL] once per process");
        check(h.logs.stream().anyMatch(m -> m.matches("appSize com\\.app: [1-9][0-9]* entries, [0-9]+ ms")), "every measurement logs entries and ms: " + h.logs);
    }

    static void pathRules() {
        FakeHost h = appHost();
        StorageStatsLogic l = new StorageStatsLogic(h);
        check(l.treeSize(CE + "/mnt", null, null) == 1008 * B, "a mount point as the walk's root is descended");
        check(l.treeSize(CE, h.lstat(EXT), null) == 104 * B, "FTS_XDEV: below the root, another filesystem's node counted, not descended: " + l.treeSize(CE, h.lstat(EXT), null) / B);
        check(l.treeSize("/nope", null, null) == 0, "missing path: 0");
        check(l.treeSize(CODE + "/self", null, null) == 1 * B, "symlink: its own blocks only");
        long[] o = new long[2];
        l.collectManualStats(CE, o, h.lstat(EXT), null);
        check(o[0] == CE_DATA && o[1] == CE_CACHE, "collectManualStats CE: data " + o[0] / B + " cache " + o[1] / B);
        long[] o2 = new long[2];
        l.collectManualStats(CE, o2, null, null);
        check(o2[0] > o[0], "without the exclusion the external tree would be counted inside CE");
        h.extRoot = null;
        StorageStatsLogic.Stats s = new StorageStatsLogic(h).queryStatsForUid(null, h.uid, PKG);
        check(s.codeBytes == CODE_BYTES && s.externalCacheBytes == 0, "no external root: no external figures");
        h.extRoot = EXT;
        StorageStatsLogic.Stats viaCe = new StorageStatsLogic(h).queryStatsForUid(null, h.uid, PKG);
        h.aliases.put("/sandbox/emulated/200", EXT);     // the root as another resolver spells it
        h.extRoot = "/sandbox/emulated/200";
        StorageStatsLogic.Stats viaAlias = new StorageStatsLogic(h).queryStatsForUid(null, h.uid, PKG);
        check(viaAlias.dataBytes == viaCe.dataBytes && viaAlias.cacheBytes == viaCe.cacheBytes && viaAlias.externalCacheBytes == EXT_CACHE,
                "external root under another path string: the CE walk still skips it (same st_dev / st_ino): " + viaAlias.dataBytes + " vs " + viaCe.dataBytes);
        h.aliases.clear();
        h.extRoot = EXT;

        FakeHost same = appHost();
        same.apps.put(PKG + "@200", new StorageStatsLogic.AppInfo(same.uid, CODE, CODE + "/base.apk", CE, CE, false, false));
        s = new StorageStatsLogic(same).queryStatsForUid(null, same.uid, PKG);
        check(s.dataBytes == CE_DATA + EXT_DATA + MEDIA, "DE == CE counted once: " + s.dataBytes);

        s = l.queryStatsForUid("1234-ABCD", h.uid, PKG);
        check(s.codeBytes == CODE_BYTES && s.dataBytes == 0 && s.cacheBytes == 0, "another volume: code only (data paths under /mnt/expand do not exist)");
        expectParcel(IOException.class, "java.lang.IllegalArgumentException: UUID a/b is malformed", "malformed uuid", () -> l.queryStatsForUid("a/b", h.uid, PKG));
        expectParcel(IOException.class, "UUID .. is malformed", "uuid '..' malformed", () -> l.queryStatsForUid("..", h.uid, PKG));

        FakeHost sys = appHost();
        sys.apps.put(PKG + "@200", new StorageStatsLogic.AppInfo(sys.uid, CODE, CODE + "/base.apk", CE, DE, true, false));
        sys.byType = true;
        s = new StorageStatsLogic(sys).queryStatsForUid(null, sys.uid, PKG);
        check(s.codeBytes == OBB && s.apkBytes == 0, "baked-in system app: code not counted");
        FakeHost upd = appHost();
        upd.apps.put(PKG + "@200", new StorageStatsLogic.AppInfo(upd.uid, CODE, CODE + "/base.apk", CE, DE, true, true));
        s = new StorageStatsLogic(upd).queryStatsForUid(null, upd.uid, PKG);
        check(s.codeBytes == CODE_BYTES + OBB, "updated system app: code counted");

        FakeHost shared = appHost();
        shared.uidPackages.put(shared.uid, new String[] {PKG, "com.app.other"});
        shared.byType = true;
        s = new StorageStatsLogic(shared).queryStatsForPackage(null, PKG, 200, PKG);
        check(s.codeBytes == CODE_BYTES + OBB && s.apkBytes == 0 && s.packageName.equals(PKG), "shared uid: this package by installd only (no by-data-type pass)");
        FakeHost artHost = appHost();
        StorageStatsLogic.Stats own = new StorageStatsLogic(artHost).queryArtManagedStats(PKG, 200, -1);
        check(own != null && own.dexoptBytes == 0 && own.curProfBytes == 0 && own.refProfBytes == 0,
                "ART stats of itself (StorageStats.getAppBytesByDataType): zeros, no exception");
        check(artHost.partials.stream().anyMatch(m -> m.contains("ArtManagerLocal")), "ART stats: [PARTIAL]: " + artHost.partials);
        // A shared target UID takes the empty-stats branch before the other-app permission check.
        FakeHost sharedArt = appHost();
        int targetUid = 20010200;
        sharedArt.apps.put("com.other@200", new StorageStatsLogic.AppInfo(targetUid, CODE, CODE + "/base.apk", CE, DE, false, false));
        sharedArt.uidPackages.put(targetUid, new String[] {"com.other", "com.other.shared"});
        StorageStatsLogic.Stats art = new StorageStatsLogic(sharedArt).queryArtManagedStats("com.other", 200, -1);
        check(art != null && art.dexoptBytes == 0 && art.codeBytes == 0, "ART stats of another shared uid: empty (AOSP skips)");
        check(sharedArt.opCalls.isEmpty(), "ART shared uid: skip before checking usage stats permission");
    }

    static void traversal() {
        // A directory that is one of its own ancestors (a loop back on the same filesystem): FTS_DC, not counted.
        FakeHost h = appHost();
        h.aliases.put(CE + "/files/loop", CE + "/files");
        StorageStatsLogic l = new StorageStatsLogic(h);
        long[] n = new long[1];
        long loop = l.treeSize(CE + "/files", null, n);
        check(loop == 32 * B, "cycle back to an ancestor: FTS_DC, neither counted nor descended: " + loop / B);
        check(n[0] > 0 && n[0] < 50, "cycle: the walk ends: " + n[0] + " entries");
        // A deep chain on a small thread stack: the walk keeps its stack on the heap, as fts does.
        FakeHost d = new FakeHost();
        d.deepN = 20000;
        StorageStatsLogic dl = new StorageStatsLogic(d);
        final long[] got = {-1};
        final Throwable[] err = {null};
        Thread t = new Thread(null, () -> {
            try { got[0] = dl.treeSize("/deep", null, null); } catch (Throwable e) { err[0] = e; }
        }, "deep", 256 * 1024);
        t.start();
        try { t.join(); } catch (InterruptedException e) { throw new RuntimeException(e); }
        check(err[0] == null && got[0] == 20001 * B, "20000-deep tree on a 256 KB stack: " + (err[0] != null ? err[0] : got[0] / B + " blocks"));
    }

    static void others() {
        FakeHost h = appHost();
        h.apps.put("com.other@200", new StorageStatsLogic.AppInfo(20010200, "/data/app/o", "/data/app/o/base.apk", "/x", "/y", false, false));
        h.uidPackages.put(20010200, new String[] {"com.other"});
        StorageStatsLogic l = new StorageStatsLogic(h);
        Throwable t = thrown(() -> l.queryStatsForPackage(null, "com.missing", 200, PKG));
        check(t instanceof StorageStatsLogic.Parcel && "com.missing".equals(((StorageStatsLogic.Parcel) t).notFoundPackage), "unknown package: NameNotFoundException in ParcelableException");
        expect(SecurityException.class, "PACKAGE_USAGE_STATS", "another app without permission", () -> l.queryStatsForPackage(null, "com.other", 200, PKG));
        expect(SecurityException.class, "PACKAGE_USAGE_STATS", "another uid without permission", () -> l.queryStatsForUid(null, 20010200, PKG));
        expect(SecurityException.class, "PACKAGE_USAGE_STATS", "user stats need permission", () -> l.queryStatsForUser(null, 200, PKG));
        expect(SecurityException.class, "PACKAGE_USAGE_STATS", "external user stats need permission", () -> { l.queryExternalStatsForUser(null, 200, PKG); return null; });
        expect(SecurityException.class, "PACKAGE_USAGE_STATS", "ART stats of another uid need permission", () -> l.queryArtManagedStats(null, 200, 20010200));
        h.perms.add("android.permission.PACKAGE_USAGE_STATS");
        expectParcel(IOException.class, null, "another app with permission: not measurable", () -> l.queryStatsForPackage(null, "com.other", 200, PKG));
        expectParcel(IOException.class, null, "another uid with permission: not measurable", () -> l.queryStatsForUid(null, 20010200, PKG));
        expectParcel(IOException.class, null, "user stats with permission: not measurable", () -> l.queryStatsForUser(null, 200, PKG));
        expectParcel(IOException.class, null, "external stats with permission: not measurable", () -> { l.queryExternalStatsForUser(null, 200, PKG); return null; });
        expect(SecurityException.class, "INTERACT_ACROSS_USERS", "user stats of another user", () -> l.queryStatsForUser(null, 0, PKG));
    }

    static void crates() {
        FakeHost h = appHost();
        StorageStatsLogic l = new StorageStatsLogic(h);
        expect(IllegalStateException.class, "Storage Crate feature is disabled.", "crates disabled (package)", () -> { l.queryCratesForPackage(null, PKG, 200, PKG); return null; });
        expect(IllegalStateException.class, "Storage Crate feature is disabled.", "crates disabled before the user check", () -> { l.queryCratesForUid(null, 5, PKG); return null; });
        expect(IllegalStateException.class, "Storage Crate feature is disabled.", "crates disabled (user)", () -> { l.queryCratesForUser(null, 200, PKG); return null; });
        h.props.put("fw.storage_crates", true);
        expectParcel(IOException.class, null, "crates of itself, enabled: not measurable", () -> { l.queryCratesForPackage(null, PKG, 200, PKG); return null; });
        expect(SecurityException.class, "MANAGE_CRATES", "crates of the user need MANAGE_CRATES", () -> { l.queryCratesForUser(null, 200, PKG); return null; });
        expect(SecurityException.class, "MANAGE_CRATES", "crates of another uid need MANAGE_CRATES", () -> { l.queryCratesForUid(null, 20010999, PKG); return null; });
    }
}
'''


def run(root):
    fails = audit(root)
    pin_out, pin_n = pins(root)
    fails += [p for p in pin_out if p.startswith('FAIL')]
    skips = [p for p in pin_out if p.startswith('SKIP')]
    jb = jdk_bin()
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        (td / 'adapter/storage').mkdir(parents=True)
        shutil.copy(root / LOGIC, td / 'adapter/storage/StorageStatsLogic.java')
        (td / 'adapter/storage/StorageStatsHostTest.java').write_text(TEST)
        srcs = [str(td / x) for x in ('adapter/storage/StorageStatsLogic.java', 'adapter/storage/StorageStatsHostTest.java')]
        r = subprocess.run([str(jb / 'javac'), '-d', str(td / 'cls')] + srcs, capture_output=True, text=True)
        if r.returncode:
            return fails + ['FAIL javac:\n' + r.stderr[-2000:]], 0, skips, pin_n
        try:
            r = subprocess.run([str(jb / 'java'), '-cp', str(td / 'cls'), 'adapter.storage.StorageStatsHostTest'],
                               capture_output=True, text=True, timeout=180)
        except subprocess.TimeoutExpired:
            return fails + ['FAIL java: timeout'], 0, skips, pin_n
        fails += [l for l in r.stdout.splitlines() if l.startswith('FAIL')]
        m = re.search(r'passed=(\d+) failed=(\d+)', r.stdout)
        if r.returncode and not m:
            fails.append('FAIL java rc=%d %s' % (r.returncode, r.stderr[-500:]))
        return fails, (int(m.group(1)) if m else 0), skips, pin_n


MUTATIONS = [
    ('MODE_DEFAULT ignores the permission', LOGIC, '                if (mHost.hasPermission(PACKAGE_USAGE_STATS)) {\n                    err = null;', '                if (false) {\n                    err = null;'),
    ('other modes allowed', LOGIC, '                err = "Package " + callingPackage', '                err = null; if (false) err = "Package " + callingPackage'),
    ('MODE_ERRORED not thrown', LOGIC, '        if (mode == MODE_ERRORED) {\n            throw new SecurityException(', '        if (false) {\n            throw new SecurityException('),
    ('enforce checks instead of notes', LOGIC, '        final String err = checkStatsPermission(callingUid, callingPackage, true);', '        final String err = checkStatsPermission(callingUid, callingPackage, false);'),
    ('cross-user not checked', LOGIC, '        if (userId != mHost.callingUserId()) {\n            mHost.enforcePermission(INTERACT_ACROSS_USERS, TAG);', '        if (false) {\n            mHost.enforcePermission(INTERACT_ACROSS_USERS, TAG);'),
    ('quota claimed', LOGIC, '        partial("isQuotaSupported");\n        return false;', '        partial("isQuotaSupported");\n        return true;'),
    ('reserved ignores the property', LOGIC, '            return mHost.systemPropertyBoolean(PROP_HAS_RESERVED, false);', '            return false;'),
    ('total without /system', LOGIC, 'long primary = roundStorageSize(mHost.totalSpace(mHost.dataDirectory())\n                    + mHost.totalSpace(mHost.rootDirectory()));', 'long primary = roundStorageSize(mHost.totalSpace(mHost.dataDirectory()));'),
    ('total not rounded', LOGIC, 'long primary = roundStorageSize(mHost.totalSpace(mHost.dataDirectory())\n                    + mHost.totalSpace(mHost.rootDirectory()));', 'long primary = (mHost.totalSpace(mHost.dataDirectory())\n                    + mHost.totalSpace(mHost.rootDirectory()));'),
    ('rounding steps past 1000', LOGIC, '            if (val > 512) {', '            if (val > 1024) {'),
    ('free = total', LOGIC, '        return mHost.usableSpace(path);', '        return mHost.totalSpace(path);'),
    ('free for other uuid is IOException', LOGIC, 'throw new Parcel(new FileNotFoundException("Failed to find a storage device for " + volumeUuid));', 'throw new Parcel(new IOException("Failed to find a storage device for " + volumeUuid));'),
    ('total for other uuid answered', LOGIC, '        throw new Parcel(new IOException("Failed to find storage device for UUID " + volumeUuid));', '        return 0;'),
    ('cache quota wrong', LOGIC, '    static final long DEFAULT_QUOTA = 64L * 1024 * 1024;', '    static final long DEFAULT_QUOTA = 64L * 1000 * 1000;'),
    ('other app measured with own dirs', LOGIC, '            enforceStatsPermission(callingUid, callingPackage);\n            throw notMeasurable("queryStatsForUid of another uid");', '            enforceStatsPermission(callingUid, callingPackage);'),
    ('cache dir not counted as cache', LOGIC, '                if (n.equals("cache") || n.equals("code_cache")) {', '                if (n.equals("cache")) {'),
    ('cache not counted as data', LOGIC, '                if (n.equals("cache") || n.equals("code_cache")) {\n                    out[1] += size;\n                }',
     '                if (n.equals("cache") || n.equals("code_cache")) {\n                    out[1] += size;\n                    continue;\n                }'),
    ('"." node not counted', LOGIC, '        out[0] += self.blocks * 512;   // "." : counted, not recursed', '        ;'),
    ('lib symlink counted', LOGIC, '                if (s.symlink && n.equals("lib")) {\n                    continue;\n                }', ''),
    ('CE == DE counted twice', LOGIC, '                if (a.deDataDir != null && !a.deDataDir.equals(a.ceDataDir)) {', '                if (a.deDataDir != null) {'),
    ('non-null uuid counts data', LOGIC, '        final boolean internal = volumeUuid == null;', '        final boolean internal = true;'),
    ('malformed uuid accepted', LOGIC, '        if (volumeUuid != null && !isValidFilename(volumeUuid)) {', '        if (false) {'),
    ('system app code counted', LOGIC, '            if (a.systemApp && !a.updatedSystemApp) continue;', '            if (false) continue;'),
    ('translate: external data dropped', LOGIC, '        s.dataBytes = p.dataSize + p.externalDataSize;', '        s.dataBytes = p.dataSize;'),
    ('translate: external cache not in cacheBytes', LOGIC, '        s.cacheBytes = p.cacheSize + p.externalCacheSize;', '        s.cacheBytes = p.cacheSize;'),
    ('by-data-type flag ignored', LOGIC, 'mHost.flag(FLAG_APP_BYTES_BY_DATA_TYPE)', 'false'),
    ('by-data-type .dm dropped', LOGIC, '        stats.dmSize += fileBytesInDir(dir, ".dm");\n', ''),
    ('packageName not set', LOGIC, '        stats.packageName = packageName;\n', ''),
    ('ART shared uid not skipped', LOGIC, '            if (defeatNullable(mHost.packagesForUid(app.uid)).length > 1) {\n                return translate(new PackageStats());\n            }\n', ''),
    ('crates enabled by default', LOGIC, '        if (!mHost.systemPropertyBoolean(PROP_STORAGE_CRATES, false)) {', '        if (!mHost.systemPropertyBoolean(PROP_STORAGE_CRATES, true)) {'),
    ('crates of the user need no permission', LOGIC, '        checkUser(userId);\n        mHost.enforcePermission(MANAGE_CRATES, callingPackage);\n        throw notMeasurable("queryCratesForUser");', '        checkUser(userId);\n        throw notMeasurable("queryCratesForUser");'),
    ('[PARTIAL] every time', LOGIC, '        if (mPartialLogged.compareAndSet(false, true)) {', '        if (true) {'),
    ('adapter: NameNotFound not rewrapped', ADAPTER, 'return new ParcelableException(new PackageManager.NameNotFoundException(p.notFoundPackage));', 'return new ParcelableException(new java.io.IOException(p.notFoundPackage));'),
    ('adapter: dataBytes not copied', ADAPTER, '        r.dataBytes = s.dataBytes;\n', ''),
    ('adapter: stat follows links', ADAPTER, 'StructStat s = Os.lstat(path);', 'StructStat s = Os.stat(path);'),
    ('adapter: free bytes not unwrapped', ADAPTER, '            return routedBytes(ROUTED_FREE, mLogic.getFreeBytes(volumeUuid, callingPackage));\n        } catch (StorageStatsLogic.Parcel p) {\n            throw parcelable(p);\n        }',
     '            return routedBytes(ROUTED_FREE, mLogic.getFreeBytes(volumeUuid, callingPackage));\n        } finally {\n        }'),
    ('adapter: free bytes logged under the total key', ADAPTER, 'routedBytes(ROUTED_FREE,', 'routedBytes(ROUTED_TOTAL,'),
    ('adapter: uid stats logged under the package key', ADAPTER, 'routedStats(ROUTED_STATS_UID,', 'routedStats(ROUTED_STATS_PACKAGE,'),
    ('adapter: bytes line logs a constant', ADAPTER, 'ev.num(AdapterLog.RoutedField.RESULT, bytes)', 'ev.num(AdapterLog.RoutedField.RESULT, 0)'),
    ('adapter: line claimed before the Logic answered', ADAPTER, '            return routedBytes(ROUTED_TOTAL, mLogic.getTotalBytes(volumeUuid, callingPackage));',
     '            AdapterLog.Routed early = AdapterLog.routedFirst(ROUTED_TOTAL);\n            return routedBytes(ROUTED_TOTAL, mLogic.getTotalBytes(volumeUuid, callingPackage));'),
    ('adapter: null stats logged as present', ADAPTER, 'if (stats == null) ev.isNull(AdapterLog.RoutedField.RESULT);', 'if (false) ev.isNull(AdapterLog.RoutedField.RESULT);'),
    ('self query notes the op', LOGIC, '            callerHasStatsPermission = checkStatsPermission(callingUid, callingPackage, false) == null;', '            callerHasStatsPermission = checkStatsPermission(callingUid, callingPackage, true) == null;'),
    ('self query enforces', LOGIC, '        if (callingUid == uid) {\n            checkStatsPermission(callingUid, callingPackage, false);', '        if (callingUid == uid) {\n            enforceStatsPermission(callingUid, callingPackage);'),
    ('XDEV ignored', LOGIC, '        if (!st.dir || st.symlink || st.dev != rootDev) return;', '        if (!st.dir || st.symlink) return;'),
    ('blocks taken as bytes', LOGIC, '            size += s.blocks * 512;\n            descend(', '            size += s.blocks;\n            descend('),
    ('external root counted inside CE', LOGIC, '                collectManualStats(a.ceDataDir, s, extNode, n);', '                collectManualStats(a.ceDataDir, s, null, n);'),
    ('external root matched by path string', LOGIC, '        final Stat extNode = extRoot == null ? null : mHost.lstat(extRoot);', '        final Stat extNode = extRoot == null ? null : (extRoot.startsWith("/sandbox") ? null : mHost.lstat(extRoot));'),
    ('excluded node counted below the root', LOGIC, '            if (s.dir && (s.sameNode(exclude) || ancestors.contains(nodeKey(s)))) continue;   // excluded / FTS_DC', '            if (s.dir && ancestors.contains(nodeKey(s))) continue;'),
    ('FTS_DC ignored', LOGIC, '            if (s.dir && (s.sameNode(exclude) || ancestors.contains(nodeKey(s)))) continue;   // excluded / FTS_DC', '            if (s.dir && s.sameNode(exclude)) continue;'),
    ('FTS_DC counted', LOGIC, '            if (s.dir && (s.sameNode(exclude) || ancestors.contains(nodeKey(s)))) continue;   // excluded / FTS_DC', '            if (s.dir && s.sameNode(exclude)) continue;\n            if (s.dir && ancestors.contains(nodeKey(s))) { size += s.blocks * 512; continue; }'),
    ('walk recursive', LOGIC, '        descend(rootPath, root, rootDev, stack, ancestors);\n        while (!stack.isEmpty()) {', '        if (root.dir && !root.symlink) { String[] ns = mHost.list(rootPath); if (ns != null) for (String c : ns) { Stat cs = mHost.lstat(rootPath + "/" + c); if (cs != null && !(cs.dir && cs.sameNode(exclude))) size += walk(rootPath + "/" + c, cs, rootDev, exclude, count); } return size; }\n        descend(rootPath, root, rootDev, stack, ancestors);\n        while (!stack.isEmpty()) {'),
    ('obb counted as data', LOGIC, 'for (String p : packageNames) ext[0] += treeSize(extRoot + "/Android/obb/" + p, null, n);', 'for (String p : packageNames) ext[1] += treeSize(extRoot + "/Android/obb/" + p, null, n);'),
    ('media not counted', LOGIC, '                    ext[1] += treeSize(extRoot + "/Android/media/" + p, null, n);\n', ''),
    ('measurement not logged', LOGIC, '        mHost.log("appSize " + String.join(",", packageNames)', '        if (false) mHost.log("appSize " + String.join(",", packageNames)'),
    ('ART stats of itself throw', LOGIC, '        return translate(new PackageStats());\n    }\n\n    // ------------------------------------------------------------------ crates', '        throw new UnsupportedOperationException("queryArtManagedStats");\n    }\n\n    // ------------------------------------------------------------------ crates'),
    ('above 512 GB: no block device branch', LOGIC, '            if (primary <= GB_512) {\n                return primary;\n            }', '            if (true) {\n                return primary;\n            }'),
    ('above 512 GB: 3 GB rounding rule dropped', LOGIC, '            return totalBytesRounded - totalBytes <= GB_3 ? totalBytesRounded : totalBytes;', '            return totalBytesRounded;'),
    ('notMeasurable [PARTIAL] every call', LOGIC, '        if (mPartialKeys.add(key)) {', '        if (true) {'),
    ('adapter: caller from Binder', ADAPTER, '            return Process.myUid();\n        }\n\n        @Override\n        public int callingUserId() {', '            return android.os.Binder.getCallingUid();\n        }\n\n        @Override\n        public int callingUserId() {'),
    ('adapter: inode dropped', ADAPTER, 's.st_blocks, s.st_dev, s.st_ino, s.st_size);', 's.st_blocks, s.st_dev, 0, s.st_size);'),
    ('appops: a denied token check answered MODE_ERRORED', 'src/framework/app-bridge/appops/java/AppOpsManagerAdapter.java', '            if (r == OH_PERMISSION_DENIED) return MODE_IGNORED;', '            if (r == OH_PERMISSION_DENIED) return MODE_ERRORED;'),
    ('PermissionMapper: PACKAGE_USAGE_STATS mapped', 'src/framework/app-bridge/package-manager/java/PermissionMapper.java', '    public static String mapToOH(String androidPermission) {', '    // android.permission.PACKAGE_USAGE_STATS\n    public static String mapToOH(String androidPermission) {'),
    ('op answer not logged', LOGIC, '        if (mPartialKeys.add("log:" + key)) {', '        if (false) {'),
    ('route dropped', SM, '            case "storagestats":\n', ''),
]


def main():
    jb = jdk_bin()
    if subprocess.run([str(jb / 'javac'), '-version'], capture_output=True).returncode:
        print('host_storagestats_test: no JDK (javac at %s does not run); set JAVA_HOME' % jb)
        return 3
    fails, passed, skips, pin_n = run(ROOT)
    for s in skips:
        print(s)
    for f in fails:
        print(f)
    audit_checks = len(AIDL) + len(HOST) + len(PLATFORM) + len(PLATFORM_ABSENT) + 2 + (0 if skips else pin_n)
    audit_fails = sum(1 for f in fails if f.startswith(('FAIL adapter', 'FAIL OHServiceManager', 'FAIL pin')))
    print('passed=%d failed=%d' % (passed + audit_checks - audit_fails, len(fails)))
    if '--selftest-mutations' in sys.argv:
        survived = 0
        for name, f, a, b in MUTATIONS:
            with tempfile.TemporaryDirectory() as td:
                td = Path(td)
                for p in (LOGIC, ADAPTER, SM) + tuple(sorted({r for _, r, _ in PLATFORM + PLATFORM_ABSENT})):
                    (td / p).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy(ROOT / p, td / p)
                s = (td / f).read_text()
                if s.count(a) != 1:
                    print('MUTATION BADPAT %s (%d)' % (name, s.count(a)))
                    survived += 1
                    continue
                (td / f).write_text(s.replace(a, b))
                f2, _, _, _ = run(td)
                survived += 0 if f2 else 1
                print('MUTATION %s %s%s' % ('KILLED  ' if f2 else 'SURVIVED', name, ('  <- ' + f2[0].splitlines()[0][:100]) if f2 else ''))
        print('mutations: %d/%d killed' % (len(MUTATIONS) - survived, len(MUTATIONS)))
        fails = fails + ['survivor'] * survived
    print('host_storagestats_test:', 'PASS' if not fails else 'FAIL')
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main())
