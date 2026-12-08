#!/usr/bin/env python3
# host-suite: darwin-safe
"""Compile the production SliceManager adapter (R-ADP-112) against AOSP 17's ISliceManager AIDL together with AOSP's
own SliceManager client code, and drive the apps' calls through them.

What is real:
- adapter.slice.SliceManagerAdapter and adapter.packagemanager.PermissionMapper (the production Android -> OH
  permission table), compiled as they are; signature permissions that production leaves unmapped get a test row by
  reflection where a scenario needs a holder;
- OHServiceManager.lookupAdapter and getAdapterBinder, cut from OHServiceManager.java as they are: SliceManager's
  constructor reaches them through ServiceManager.getServiceOrThrow (cut from AOSP's ServiceManager) and gets the
  "slice" Binder by reflection on the real adapter class;
- ISliceManager, generated from the AOSP 17 AIDL (the abstract method set is AOSP's, so javac checks that the adapter
  answers every method);
- a slice of AOSP 17 android.app.slice.SliceManager cut from the AOSP source as it is: its fields, the constructor
  (getServiceOrThrow) and every method that calls the service (getPinnedSlices, pinSlice, unpinSlice, hasSliceAccess,
  getPinnedSpecs, checkSlicePermission, enforceSlicePermission, grant / revokeSlicePermission,
  grantPermissionFromUser);
- android.net.Uri (with its UriCodec) and android.app.slice.SliceSpec, compiled from the AOSP source as they are;
- ContentProvider's user-id helpers (getUserIdFromAuthority, getUserIdFromUri, getAuthorityWithoutUserId,
  getUriWithoutUserId, uriHasUserId, maybeAddUserId), FrameworkParsingPackageUtils.validateName and the FileUtils
  ext-filename checks under it, cut from the AOSP source as they are.
The platform boundary is a fixture: Process / UserHandle identity, the permission answers (the package's parsed
<uses-permission> list; PackageManagerAdapter.checkPermission answers granted for everything, as its OH fallback does,
and must not decide; AppOpsManagerAdapter.verifyOhPermission's OH grants, given directly by each scenario), the
parsed provider manifests (AndroidPackageResolver: own providers parsed on demand, other packages only once parsed),
PackageManagerAdapter's uid facts, Binder tokens, and the annotation / Parcel / Log stand-ins Uri needs to compile.
Binder.getCallingUid() is another app's uid throughout (the app thread serving an incoming call): the service must
still answer for this process.

Every AOSP answer the adapter reproduces is pinned (file, text) against the AOSP tree; constants are read from it.
A run passes only with rc 0 and exactly one "passed=N failed=0" line.  The harness reports a failed check (an
AssertionError: a check or a fixture's assertion) as "passed=N failed=1 CHECK <error>" and an exception of the code
under test (a RuntimeException the scenario did not expect) as "passed=N failed=1 UNEXPECTED <exception>", both with
exit 1.  Any other Throwable (LinkageError, NoClassDefFoundError, VerifyError, ExceptionInInitializerError, ...),
also one the routing code swallowed (getAdapterBinder catches Throwable; the OHEnvironment fixture records it), is a
fault of the run: "passed=N failed=0 ERROR <error>" with exit 2.  A throwable of any other thread (a worker's, or an
uncaught one through the default handler) fails the run the same way (a JVM error: ERROR; anything else: CHECK), and
the runner scores any output with uncaught-exception text ("Exception in thread") as ERROR.
--selftest-mutations applies MUTATIONS one at a time (in parallel) and classifies each: KILLED (it compiled and the
JVM exited 1 with exactly one CHECK or UNEXPECTED summary), NOCOMPILE (javac refused it; not a kill), SURVIVED (rc 0
with failed=0), ERROR (anything else: a JVM error, a crash, a missing or inconsistent summary, a tool fault; never a
kill).  Every mutant must be KILLED.  It then runs RUNNER_SELFTEST, injected faults with a known verdict (JVM errors
thrown and swallowed, a missing Java launcher, a real behaviour change, no change); each must get exactly its
verdict.  --inject-tool-failure gives every mutant run a Java launcher that does not exist (every mutant must then be
ERROR and the gate must fail).
AOSP: $AOSP_ROOT, else ~/aosp, ~/aosp, ~/aosp,
~/aosp.  JDK: $JAVA_HOME/bin, else the AOSP prebuilt jdk21, else PATH.
Run: python3 tool/tests/host_slice_test.py [--selftest-mutations [--inject-tool-failure]]
"""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from routed_fixture import with_routed  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
BRIDGE = ROOT / 'src/framework/app-bridge'
ADAPTER = BRIDGE / 'slice/java/SliceManagerAdapter.java'
ROUTE = BRIDGE / 'core/java/OHServiceManager.java'
PERMISSION_MAPPER = BRIDGE / 'package-manager/java/PermissionMapper.java'

FB = 'frameworks/base/'
SLICE = FB + 'core/java/android/app/slice/'
AIDL = SLICE + 'ISliceManager.aidl'
CLIENT = SLICE + 'SliceManager.java'
SPEC = SLICE + 'SliceSpec.java'
PROVIDER_CLIENT = SLICE + 'SliceProvider.java'
URI = FB + 'core/java/android/net/Uri.java'
URI_CODEC = FB + 'core/java/android/net/UriCodec.java'
CONTENT_PROVIDER = FB + 'core/java/android/content/ContentProvider.java'
PARSING = FB + 'core/java/android/content/pm/parsing/FrameworkParsingPackageUtils.java'
FILE_UTILS = FB + 'core/java/android/os/FileUtils.java'
SERVICE_MANAGER = FB + 'core/java/android/os/ServiceManager.java'
SVCDIR = FB + 'services/core/java/com/android/server/slice/'
SVC = SVCDIR + 'SliceManagerService.java'
PINNED = SVCDIR + 'PinnedSliceState.java'
PERMS = SVCDIR + 'SlicePermissionManager.java'
CLIENT_PERMS = SVCDIR + 'SliceClientPermissions.java'
REGISTRY = FB + 'core/java/android/app/SystemServiceRegistry.java'
SYSTEM_SERVER = FB + 'services/java/com/android/server/SystemServer.java'
APPOPS = FB + 'core/java/android/app/AppOpsManager.java'
APPOPS_SVC = FB + 'services/core/java/com/android/server/appop/AppOpsService.java'
CONTEXT_IMPL = FB + 'core/java/android/app/ContextImpl.java'
COMPUTER = FB + 'services/core/java/com/android/server/pm/ComputerEngine.java'
MANIFEST = FB + 'core/res/AndroidManifest.xml'
PERM_POLICY = FB + 'services/permission/java/com/android/server/permission/access/permission/AppIdPermissionPolicy.kt'

# (AOSP file, text that must still be there): the behaviour the adapter and the harness reproduce.
AOSP_PINS = [
    # The fetcher and the service start.
    (REGISTRY, 'registerService(Context.SLICE_SERVICE, SliceManager.class,'),
    (REGISTRY, 'return new SliceManager(ctx.getOuterContext(),'),
    (REGISTRY, 'onServiceNotFound(e);'),
    (SYSTEM_SERVER, 'if (!mPackageManager.hasSystemFeature(PackageManager.FEATURE_SLICES_DISABLED)) {'),
    (SYSTEM_SERVER, 'mSystemServiceManager.startService(SliceManagerService.Lifecycle.class);'),
    # getPinnedSlices: only verifyCaller, then this package's pins for this user, without the user id.
    (SVC, 'public Uri[] getPinnedSlices(String pkg) {\n        verifyCaller(pkg);'),
    (SVC, 'if (Objects.equals(pkg, state.getPkg())) {'),
    (SVC, 'int userId = ContentProvider.getUserIdFromUri(uri, callingUser);'),
    (SVC, 'ret.add(ContentProvider.getUriWithoutUserId(uri));'),
    (SVC, 'return ret.toArray(new Uri[ret.size()]);'),
    (CLIENT, 'return Arrays.asList(mService.getPinnedSlices(mContext.getPackageName()));'),
    # pinSlice / unpinSlice / getPinnedSpecs / hasSliceAccess.
    (SVC, '        verifyCaller(pkg);\n        enforceAccess(pkg, uri);\n'
          '        int user = Binder.getCallingUserHandle().getIdentifier();\n        uri = maybeAddUserId(uri, user);\n'
          '        String slicePkg = getProviderPkg(uri, user);\n        getOrCreatePinnedSlice(uri, slicePkg).pin(pkg, specs, token);'),
    (SVC, 'uri = maybeAddUserId(uri, Binder.getCallingUserHandle().getIdentifier());'),
    (SVC, 'if (slice != null && slice.unpin(pkg, token)) {'),
    (SVC, '} catch (IllegalStateException exception) {\n            Slog.w(TAG, exception.getMessage());'),
    (SVC, 'mPinnedSlicesByUri.remove(uri).destroy();'),
    (SVC, 'return getPinnedSlice(uri).getSpecs();'),
    (SVC, 'throw new IllegalStateException(String.format("Slice %s not pinned",'),
    (SVC, 'return hasFullSliceAccess(pkg, Binder.getCallingUserHandle().getIdentifier());'),
    (SVC, 'boolean ret = isDefaultHomeApp(pkg, userId) || isAssistant(pkg, userId)'),
    (SVC, '|| isGrantedFullAccess(pkg, userId);'),
    (PINNED, 'mListeners.put(token, new ListenerInfo(token, pkg, true,'),
    (PINNED, 'token.linkToDeath(mDeathRecipient, 0);'),
    (PINNED, '            mergeSpecs(specs);\n            setSlicePinned(true);'),
    (PINNED, 'token.unlinkToDeath(mDeathRecipient, 0);\n            mListeners.remove(token);'),
    (PINNED, 'return !mPinnedPkgs.isEmpty() || !mListeners.isEmpty();'),
    (PINNED, 'if (mSupportedSpecs == null) {\n                mSupportedSpecs = supportedSpecs;'),
    (PINNED, 'if (other.getRevision() < s.getRevision()) {'),
    (PINNED, '}).filter(s -> s != null).toArray(SliceSpec[]::new);'),
    (PINNED, 'if (!l.token.isBinderAlive()) {'),
    (PINNED, 'mService.getHandler().post(this::handleSendPinned);'),
    (PINNED, 'client.call(SliceProvider.METHOD_PIN, null, b);'),
    (PROVIDER_CLIENT, 'throw new SecurityException("Only the system can pin/unpin slices");'),
    # enforceAccess / enforceOwner / getProviderPkg / verifyCaller / enforceCrossUser.
    (SVC, 'if (checkAccess(pkg, uri, Binder.getCallingUid(), Binder.getCallingPid())'),
    (SVC, 'if (!Objects.equals(pkg, getProviderPkg(uri, userId))) {'),
    (SVC, 'throw new SecurityException("Access to slice " + uri + " is required");'),
    (SVC, '        }\n        enforceCrossUser(pkg, uri);\n    }'),
    (SVC, 'getContext().enforceCallingOrSelfPermission(permission.INTERACT_ACROSS_USERS_FULL,'),
    (SVC, '"Slice interaction across users requires INTERACT_ACROSS_USERS_FULL");'),
    (SVC, 'if (!Objects.equals(getProviderPkg(uri, user), pkg) || pkg == null) {'),
    (SVC, 'throw new SecurityException("Caller must own " + uri);'),
    (SVC, 'String providerName = getUriWithoutUserId(uri).getAuthority();'),
    (SVC, 'providerName, 0, getUserIdFromUri(uri, user));'),
    (COMPUTER, 'if (!mUserManager.exists(userId)) return null;'),
    (SVC, 'mAppOps.checkPackage(Binder.getCallingUid(), pkg);'),
    (APPOPS, '"Package " + packageName + " does not belong to " + uid);'),
    (APPOPS_SVC, 'public int checkPackage(int uid, String packageName) {\n        Objects.requireNonNull(packageName);'),
    (APPOPS_SVC, '        if (pkgUid != uid) {\n            if (!suppressErrorLogs) {'),
    (APPOPS_SVC, '} catch (SecurityException ignored) {\n            return AppOpsManager.MODE_ERRORED;'),
    # Grants.
    (SVC, '        verifyCaller(pkg);\n        int user = Binder.getCallingUserHandle().getIdentifier();\n'
          '        enforceOwner(pkg, uri, user);\n        mPermissions.grantSliceAccess(toPkg, user, pkg, user, uri);'),
    (SVC, '        enforceOwner(pkg, uri, user);\n        mPermissions.revokeSliceAccess(toPkg, user, pkg, user, uri);'),
    (PERMS, '        PkgUser pkgUser = new PkgUser(pkg, userId);\n        PkgUser providerPkgUser = new PkgUser(providerPkg, providerUser);\n\n'
            '        SliceClientPermissions client = getClient(pkgUser);\n        client.grantUri(uri, providerPkgUser);'),
    (PERMS, 'client.revokeUri(uri, providerPkgUser);'),
    (PERMS, 'int providerUserId = ContentProvider.getUserIdFromUri(uri, userId);'),
    (PERMS, 'return client.hasFullAccess()\n                || client.hasPermission(ContentProvider.getUriWithoutUserId(uri), providerUserId);'),
    (PERMS, 'String error = FrameworkParsingPackageUtils.validateName(\n                    mPkg,\n'
            '                    false /* requireSeparator */,\n                    true /* requireFilename */);'),
    (PERMS, 'throw new IllegalArgumentException((error));'),
    (PERMS, 'return mPkg.hashCode() + mUserId;'),
    (PERMS, 'return Objects.equals(other.mPkg, mPkg) && other.mUserId == mUserId;'),
    (CLIENT_PERMS, 'if (!Objects.equals(ContentResolver.SCHEME_CONTENT, uri.getScheme())) return false;'),
    (CLIENT_PERMS, 'SliceAuthority authority = getAuthority(new PkgUser(uri.getAuthority(), userId));'),
    (CLIENT_PERMS, 'return authority != null && authority.hasPermission(uri.getPathSegments());'),
    (CLIENT_PERMS, 'new PkgUser(uri.getAuthority(), providerPkg.getUserId()),'),
    (CLIENT_PERMS, '                if (isPathPrefixMatch(existing, pathSegs)) {\n                    // Nothing to add here.\n'
                   '                    return;\n                }\n                if (isPathPrefixMatch(pathSegs, existing)) {\n'
                   '                    mPaths.removeAt(i);'),
    (CLIENT_PERMS, '                if (isPathPrefixMatch(pathSegs, existing)) {\n                    changed = true;'),
    (CLIENT_PERMS, 'if (isPathPrefixMatch(p, path.toArray(new String[path.size()]))) {'),
    # checkSlicePermission.
    (SVC, 'for (String p : mContext.getPackageManager().getPackagesForUid(uid)) {'),
    (SVC, 'if (mPermissions.hasPermission(pkg, userId, uri)) {'),
    (SVC, 'if (autoGrantPermissions != null && callingPkg != null) {'),
    (SVC, '            enforceOwner(callingPkg, uri, userId);\n            // b/208232850: Needs to verify caller before granting slice access\n'
          '            verifyCaller(callingPkg);'),
    (SVC, 'if (mContext.checkPermission(perm, pid, uid) == PERMISSION_GRANTED) {'),
    (SVC, 'mPermissions.grantSliceAccess(pkg, userId, providerPkg, providerUser, uri);\n                    return PackageManager.PERMISSION_GRANTED;'),
    (CONTEXT_IMPL, 'throw new IllegalArgumentException("permission is null");'),
    (CLIENT, 'if (UserHandle.isSameApp(uid, Process.myUid())) {'),
    (CLIENT, 'throw new SecurityException("User " + uid + " does not have slice permission for "'),
    # grantPermissionFromUser, backup.
    (SVC, '        verifyCaller(callingPkg);\n        getContext().enforceCallingOrSelfPermission(permission.MANAGE_SLICE_PERMISSIONS,'),
    (SVC, '"Slice granting requires MANAGE_SLICE_PERMISSIONS");'),
    (CONTEXT_IMPL, '? "Neither user " + uid + " nor current process has "'),
    (SVC, 'if (Binder.getCallingUid() != SYSTEM_UID) {\n            throw new SecurityException("Caller must be system");'),
    # The requested-permission rule of the permission helper.
    (PERM_POLICY, 'if (permissionName !in requestedPermissions) {'),
    # Package removal (SliceManagerService's receiver; SlicePermissionManager.removePkg): not modelled, [PARTIAL].
    (SVC, 'filter.addAction(Intent.ACTION_PACKAGE_DATA_CLEARED);'),
    (SVC, '                    if (!replacing) {\n                        mPermissions.removePkg(pkg, userId);'),
    (SVC, 'Slog.w(TAG, "Intent broadcast does not contain package name: " + intent);'),
    (PERMS, '        SliceClientPermissions client = getClient(pkgUser);\n        client.clear();'),
    # The ContentProvider TAG the cut helpers log under.
    (CONTENT_PROVIDER, 'private static final String TAG = "ContentProvider";'),
]

# Protection levels (core AndroidManifest.xml) the permission answers rely on.
PROTECTION = {
    'MANAGE_SLICE_PERMISSIONS': 'signature',
    'INTERACT_ACROSS_USERS_FULL': 'signature|installer|module|role',
    'INTERNET': 'normal|instant',
}

# name -> (AOSP file, regex) for the constants the fixtures use.
CONSTANTS = {
    'SLICE_SERVICE': (FB + 'core/java/android/content/Context.java', r'public static final String SLICE_SERVICE = "(\w+)";'),
    'SCHEME_CONTENT': (FB + 'core/java/android/content/ContentResolver.java', r'public static final String SCHEME_CONTENT = "(\w+)";'),
    'USER_NULL': (FB + 'core/java/android/os/UserHandle.java', r'public static final @UserIdInt int USER_NULL = (-?\d+);'),
    'USER_CURRENT': (FB + 'core/java/android/os/UserHandle.java', r'public static final @UserIdInt int USER_CURRENT = (-?\d+);'),
    'PER_USER_RANGE': (FB + 'core/java/android/os/UserHandle.java', r'public static final int PER_USER_RANGE = (\d+);'),
    'SYSTEM_UID': (FB + 'core/java/android/os/Process.java', r'public static final int SYSTEM_UID = (\d+);'),
    'MAX_FILE_NAME_SIZE': (PARSING, r'private static final int MAX_FILE_NAME_SIZE = (\d+);'),
}

# The parts of AOSP sources compiled as they are (start line; each runs to its closing brace).
CLIENT_PARTS = [
    '    public SliceManager(Context context, Handler handler) throws ServiceNotFoundException {\n',
    '    public void pinSlice(@NonNull Uri uri, @NonNull Set<SliceSpec> specs) {\n',
    '    public void unpinSlice(@NonNull Uri uri) {\n',
    '    public boolean hasSliceAccess() {\n',
    '    public @NonNull Set<SliceSpec> getPinnedSpecs(Uri uri) {\n',
    '    public @NonNull List<Uri> getPinnedSlices() {\n',
    '    public @PermissionResult int checkSlicePermission(@NonNull Uri uri, int pid, int uid) {\n',
    '    public void grantSlicePermission(@NonNull String toPackage, @NonNull Uri uri) {\n',
    '    public void revokeSlicePermission(@NonNull String toPackage, @NonNull Uri uri) {\n',
    '    public void enforceSlicePermission(Uri uri, int pid, int uid, String[] autoGrantPermissions) {\n',
    '    public void grantPermissionFromUser(Uri uri, String pkg, boolean allSlices) {\n',
]
CLIENT_FIELDS = ('    private final ISliceManager mService;\n    private final Context mContext;\n'
                 '    private final IBinder mToken = new Binder();\n')
PROVIDER_PARTS = [
    '    public static int getUserIdFromAuthority(String auth, int defaultUserId) {\n',
    '    public static int getUserIdFromUri(Uri uri, int defaultUserId) {\n',
    '    public static String getAuthorityWithoutUserId(String auth) {\n',
    '    public static Uri getUriWithoutUserId(Uri uri) {\n',
    '    public static boolean uriHasUserId(Uri uri) {\n',
    '    public static Uri maybeAddUserId(Uri uri, int userId) {\n',
]
PARSING_PARTS = ['    public static String validateName(String name, boolean requireSeparator,\n            boolean requireFilename) {\n']
FILE_UTILS_PARTS = [
    '    private static boolean isValidExtFilenameChar(char c) {\n',
    '    public static boolean isValidExtFilename(String name) {\n',
    '    public static String buildValidExtFilename(String name) {\n',
    '    private static void trimFilename(StringBuilder res, int maxBytes) {\n',
]
SERVICE_MANAGER_PARTS = [
    '    public static IBinder getServiceOrThrow(String name) throws ServiceNotFoundException {\n',
    '    public static class ServiceNotFoundException extends Exception {\n',
]

CLIENT_HEAD = r'''package android.app.slice;

import static android.content.pm.PackageManager.PERMISSION_DENIED;

import android.content.Context;
import android.net.Uri;
import android.os.Binder;
import android.os.Handler;
import android.os.IBinder;
import android.os.Process;
import android.os.RemoteException;
import android.os.ServiceManager;
import android.os.ServiceManager.ServiceNotFoundException;
import android.os.UserHandle;
import android.util.ArraySet;
import java.util.Arrays;
import java.util.List;
import java.util.Set;

/** A slice of AOSP 17 SliceManager: its fields and the members below are cut from the AOSP source. */
public class SliceManager {
'''

PROVIDER_HEAD = r'''package android.content;

import android.net.Uri;
import android.os.UserHandle;
import android.text.TextUtils;
import android.util.Log;

/** ContentProvider's user-id helpers, cut from the AOSP source. */
public abstract class ContentProvider {
    private static final String TAG = "ContentProvider";

'''

PARSING_HEAD = r'''package android.content.pm.parsing;

import android.os.FileUtils;

/** FrameworkParsingPackageUtils.validateName, cut from the AOSP source. */
public class FrameworkParsingPackageUtils {
    private static final int MAX_FILE_NAME_SIZE = %(MAX_FILE_NAME_SIZE)s;

'''

FILE_UTILS_HEAD = r'''package android.os;

import android.text.TextUtils;
import java.nio.charset.StandardCharsets;

/** FileUtils' ext4 file-name checks, cut from the AOSP source. */
public class FileUtils {
'''

SERVICE_MANAGER_HEAD = r'''package android.os;

/** ServiceManager.getServiceOrThrow cut from the AOSP source; getService is the installed OHServiceManager's. */
public final class ServiceManager {
    /** ServiceManager.getService -> sServiceManager (OHServiceManager) -> lookupAdapter(name). */
    public static IBinder getService(String name) {
        return adapter.core.OHServiceManagerSlice.lookup(name);
    }

'''


def fixtures(c):
    return {
        'android.annotation.NonNull': '@interface NonNull {}',
        'android.annotation.Nullable': '@interface Nullable {}',
        'android.annotation.SystemApi': '@interface SystemApi {}',
        'android.compat.annotation.UnsupportedAppUsage': '@interface UnsupportedAppUsage {}',
        'android.content.Intent': 'class Intent { public static boolean isAccessUriMode(int flags) { throw new AssertionError("Intent"); } }',
        'android.content.pm.Flags': 'class Flags {}',
        'android.os.Environment': '''class Environment {
            public static java.io.File getExternalStorageDirectory() { throw new AssertionError("Environment"); }
            public static java.io.File getLegacyExternalStorageDirectory() { throw new AssertionError("Environment"); }
            public static boolean isExternalStorageEmulated() { throw new AssertionError("Environment"); } }''',
        'android.os.StrictMode': '''class StrictMode {
            public static void onFileUriExposed(android.net.Uri u, String l) { throw new AssertionError("StrictMode"); }
            public static void onContentUriWithoutPermission(android.net.Uri u, String l) { throw new AssertionError("StrictMode"); } }''',
        # In process nothing is parceled.
        'android.os.Parcel': '''class Parcel {
            public int readInt() { throw new AssertionError("Parcel"); } public void writeInt(int v) { throw new AssertionError("Parcel"); }
            public String readString() { throw new AssertionError("Parcel"); } public void writeString(String v) { throw new AssertionError("Parcel"); }
            public String readString8() { throw new AssertionError("Parcel"); } public void writeString8(String v) { throw new AssertionError("Parcel"); } }''',
        'android.os.Parcelable': '''interface Parcelable { int describeContents(); void writeToParcel(Parcel dest, int flags);
            interface Creator<T> { T createFromParcel(Parcel source); T[] newArray(int size); } }''',
        'android.util.Log': '''class Log { public static final java.util.List<String> lines = new java.util.ArrayList<>();
            public static int w(String t, String m) { lines.add(t + " " + m); return 0; }
            public static int w(String t, String m, Throwable e) { lines.add(t + " " + m); return 0; } }''',
        'android.text.TextUtils': '''class TextUtils {
            public static boolean isEmpty(CharSequence str) { return str == null || str.length() == 0; } }''',
        'android.util.ArrayMap': 'class ArrayMap<K, V> extends java.util.LinkedHashMap<K, V> {}',
        'android.util.ArraySet': '''class ArraySet<E> extends java.util.LinkedHashSet<E> {
            public ArraySet() {} public ArraySet(java.util.Collection<? extends E> c) { super(c); } }''',
        'android.app.ActivityThread': 'class ActivityThread { public static String packageName; '
                                     'public static String currentPackageName() { return packageName; } }',
        'android.content.Context': '''class Context { public static final String SLICE_SERVICE = "%(SLICE_SERVICE)s";
            private final String pkg; public Context(String pkg) { this.pkg = pkg; }
            public String getPackageName() { return pkg; } }''' % c,
        'android.content.ContentResolver': 'class ContentResolver { public static final String SCHEME_CONTENT = "%(SCHEME_CONTENT)s"; }' % c,
        'android.content.pm.PackageManager': 'class PackageManager { public static final int PERMISSION_GRANTED = 0, PERMISSION_DENIED = -1; }',
        'android.content.pm.PermissionInfo': '''class PermissionInfo { public static final int PROTECTION_NORMAL = 0,
            PROTECTION_DANGEROUS = 1, PROTECTION_SIGNATURE = 2, PROTECTION_MASK_BASE = 0xf; }''',
        'android.content.pm.ProviderInfo': '''class ProviderInfo { public String packageName, authority; public boolean enabled;
            public ProviderInfo(String pkg, String authority, boolean enabled) {
                packageName = pkg; this.authority = authority; this.enabled = enabled; } }''',
        'android.os.IBinder': '''interface IBinder {
            interface DeathRecipient { void binderDied(); }
            void linkToDeath(DeathRecipient recipient, int flags) throws RemoteException;
            boolean unlinkToDeath(DeathRecipient recipient, int flags);
            boolean isBinderAlive(); }''',
        'android.os.IInterface': 'interface IInterface { IBinder asBinder(); }',
        'android.os.Binder': '''class Binder implements IBinder {
            // The app thread may be serving another app's incoming call: Binder's calling uid is not the caller here.
            public static int callingUid = 20010099;
            public static int getCallingUid() { return callingUid; }
            // A local Binder: linkToDeath / unlinkToDeath are no-ops (AOSP Binder.java).
            public void linkToDeath(DeathRecipient recipient, int flags) {}
            public boolean unlinkToDeath(DeathRecipient recipient, int flags) { return true; }
            public boolean isBinderAlive() { return true; } }''',
        'android.os.Handler': 'class Handler {}',
        'android.os.Process': '''class Process { public static final int SYSTEM_UID = %(SYSTEM_UID)s;
            public static int myUid() { return 20010000; } public static int myPid() { return 4321; } }''' % c,
        'android.os.RemoteException': '''class RemoteException extends Exception {
            public RuntimeException rethrowFromSystemServer() { return new RuntimeException(this); } }''',
        'android.os.UserHandle': '''class UserHandle { public static final int USER_NULL = %(USER_NULL)s, USER_CURRENT = %(USER_CURRENT)s,
                PER_USER_RANGE = %(PER_USER_RANGE)s;
            public static int getUserId(int uid) { return uid / PER_USER_RANGE; }
            public static int getAppId(int uid) { return uid %% PER_USER_RANGE; }
            public static boolean isSameApp(int uid1, int uid2) { return getAppId(uid1) == getAppId(uid2); } }''' % c,
        'adapter.appops.AppOpsManagerAdapter': '''class AppOpsManagerAdapter { public static java.util.Set<String> granted = new java.util.HashSet<>();
            public static int verifyOhPermission(int uid, String pkg, String permission) {
                if (uid != 20010000) throw new AssertionError("verified for uid " + uid);
                return granted.contains(permission) ? 0 : -1; } }''',
        'adapter.packagemanager.AndroidPackageResolver': '''class AndroidPackageResolver {
            public static java.util.Map<String, Integer> levels = new java.util.HashMap<>();
            public static java.util.Map<String, java.util.List<String>> requested = new java.util.HashMap<>();
            /** Each package's manifest providers (authority as declared, possibly ";"-separated). */
            public static java.util.Map<String, java.util.List<android.content.pm.ProviderInfo>> providers = new java.util.LinkedHashMap<>();
            /** The packages this process has parsed (production: sParsed); resolveContentProvider walks only these. */
            public static java.util.Set<String> parsed = new java.util.LinkedHashSet<>();
            public static java.util.Map<String, Integer> frameworkPermissionLevels() { return levels; }
            public static java.util.List<String> requestedPermissions(String pkg) { return requested.get(pkg); }
            /** The package's own declared provider, parsed on demand, whatever its enabled state. */
            public static final class StaleProviderDeclaration extends IllegalStateException {}
            public static String staleAuthority;
            public static android.content.pm.ProviderInfo findDeclaredProvider(String pkg, String authority) {
                if (pkg == null || authority == null) return null;
                if (authority.equals(staleAuthority)) throw new StaleProviderDeclaration();
                java.util.List<android.content.pm.ProviderInfo> list = providers.get(pkg);
                if (list == null) return null;
                parsed.add(pkg);
                for (android.content.pm.ProviderInfo pi : list)
                    for (String seg : pi.authority.split(";")) if (authority.equals(seg.trim())) return pi;
                return null; }
            public static boolean isEnabledNow(android.content.pm.ProviderInfo pi) { return pi.enabled; }
            public static android.content.pm.ProviderInfo resolveContentProvider(String authority, int flags) {
                if (flags != 0) throw new AssertionError("resolveContentProvider flags " + flags);
                if (authority == null) return null;
                for (String pkg : parsed)
                    for (android.content.pm.ProviderInfo pi : providers.get(pkg))
                        for (String seg : pi.authority.split(";")) if (authority.equals(seg)) return pi.enabled ? pi : null;
                return null; } }''',
        'adapter.packagemanager.PackageManagerAdapter': '''class PackageManagerAdapter {
            public static java.util.Map<String, Integer> uids = new java.util.HashMap<>();
            public static java.util.Map<Integer, String[]> packages = new java.util.HashMap<>();
            public static PackageManagerAdapter getInstance() { return new PackageManagerAdapter(); }
            // OHBundleMgrClient::checkPermission answers granted for any installed bundle: never a source of truth.
            public int checkPermission(String perm, String pkg, int user) { return 0; }
            public int getPackageUid(String pkg, long flags, int user) {
                if (user != 200) throw new AssertionError("uid query for user " + user);
                Integer u = uids.get(pkg); return u == null ? -1 : u; }
            /** null when the adapter cannot resolve the uid. */
            public String[] getPackagesForUid(int uid) throws android.os.RemoteException {
                String[] p = packages.get(uid); return p == null ? null : p.clone(); } }''',
        'adapter.core.AdapterLog': with_routed('''class AdapterLog { public static String last;
            public static final java.util.List<String> lines = new java.util.ArrayList<>();
            public static void partial(String tag, String msg) { last = "PARTIAL " + msg; lines.add(last); }
            public static void deferred(String tag, String msg) { last = "DEFERRED " + msg; lines.add(last); }
            public static void w(String tag, String msg) { last = "W " + msg; lines.add(last); }
            public static void i(String tag, String msg) {}
            public static void e(String tag, String msg) { lines.add("E " + msg); } }'''),
        'adapter.core.OHEnvironment': '''class OHEnvironment { static final ThreadLocal<Boolean> sSystemContextBootstrap = new ThreadLocal<>();
            public static int ensured;
            /** A JVM error getAdapterBinder swallowed (it catches Throwable): a fault of the run, never a kill. */
            public static Throwable swallowedError;
            static void ensureSystemContext() { ensured++; }
            static void logCauseChain(String tag, String what, Throwable t) {
                for (Throwable c = t; c != null; c = c.getCause()) {
                    if (c instanceof Error && !(c instanceof AssertionError) && swallowedError == null) swallowedError = c;
                } } }''',
    }


HARNESS = r'''
import adapter.appops.AppOpsManagerAdapter;
import adapter.core.AdapterLog;
import adapter.core.OHEnvironment;
import adapter.core.OHServiceManagerSlice;
import adapter.packagemanager.AndroidPackageResolver;
import adapter.packagemanager.PackageManagerAdapter;
import adapter.packagemanager.PermissionMapper;
import adapter.slice.SliceManagerAdapter;
import android.app.ActivityThread;
import android.app.slice.ISliceManager;
import android.app.slice.SliceManager;
import android.app.slice.SliceSpec;
import android.content.Context;
import android.content.pm.ProviderInfo;
import android.net.Uri;
import android.os.Handler;
import android.os.IBinder;
import android.os.RemoteException;
import android.os.ServiceManager;
import java.util.Arrays;
import java.util.List;
import java.util.Set;

public class Main {
    static int passed;
    static final String OWN = "apps.r.compass", HOST = "com.example.host", SHARED = "apps.r.compass.sibling";
    static final int UID = 20010000, HOST_UID = 20010042, PID = 4321, HOST_PID = 7777;
    static final String NAV = "content://apps.r.compass.slices/navigation";
    static final String IAUF = "android.permission.INTERACT_ACROSS_USERS_FULL",
            MSP = "android.permission.MANAGE_SLICE_PERMISSIONS", INTERNET = "android.permission.INTERNET",
            RES = "android.permission.READ_EXTERNAL_STORAGE", CAMERA = "android.permission.CAMERA";
    static final SliceSpec BASIC1 = new SliceSpec("androidx.slice.BASIC", 1), BASIC2 = new SliceSpec("androidx.slice.BASIC", 2),
            LIST1 = new SliceSpec("androidx.slice.LIST", 1);
    static ISliceManager service;

    static void check(boolean good, String name) {
        if (!good) throw new AssertionError(name);
        passed++;
    }

    static RuntimeException thrown(Runnable call) {
        try {
            call.run();
        } catch (RuntimeException e) {
            return e;
        }
        return null;
    }

    static void rejects(Class<? extends RuntimeException> type, String message, Runnable call) {
        RuntimeException e = thrown(call);
        check(e != null && e.getClass() == type && (message == null || message.equals(e.getMessage())),
                "expected " + type.getSimpleName() + " <" + message + ">, got " + e);
    }

    static void rejectsSecurity(String message, Runnable call) {
        rejects(SecurityException.class, message, call);
    }

    static void ok(String name, Runnable call) {
        RuntimeException e = thrown(call);
        check(e == null, name + ": unexpected " + e);
    }

    /** Signature permissions production PermissionMapper leaves unmapped: a scenario that needs a holder gives them a test row. */
    static final java.util.Map<String, String> TEST_ROWS = java.util.Map.of(
            MSP, "ohos.permission.TEST_MANAGE_SLICE_PERMISSIONS", IAUF, "ohos.permission.TEST_INTERACT_ACROSS_USERS_FULL");

    @SuppressWarnings("unchecked")
    static void testRow(String permission, String oh) {
        try {
            java.lang.reflect.Field f = PermissionMapper.class.getDeclaredField("sAndroidToOH");
            f.setAccessible(true);
            java.util.Map<String, String> rows = (java.util.Map<String, String>) f.get(null);
            if (oh == null) rows.remove(permission); else rows.put(permission, oh);
        } catch (ReflectiveOperationException e) {
            throw new Error("harness: PermissionMapper test row", e);
        }
    }

    static void request(String permission, boolean requested) {
        List<String> list = AndroidPackageResolver.requested.computeIfAbsent(OWN, k -> new java.util.ArrayList<>());
        list.remove(permission);
        if (requested) list.add(permission);
    }

    static void ohGrant(String permission, boolean granted) {
        if (TEST_ROWS.containsKey(permission)) testRow(permission, TEST_ROWS.get(permission));
        for (String oh : PermissionMapper.mapToOHAll(permission)) {
            if (granted) AppOpsManagerAdapter.granted.add(oh); else AppOpsManagerAdapter.granted.remove(oh);
        }
    }

    static void grant(String permission, boolean held) {
        request(permission, held);
        ohGrant(permission, held);
    }

    static void provider(String pkg, String authority, boolean enabled) {
        AndroidPackageResolver.providers.computeIfAbsent(pkg, k -> new java.util.ArrayList<>())
                .add(new ProviderInfo(pkg, authority, enabled));
    }

    /**
     * SystemServiceRegistry's slice fetcher (pinned): CachedServiceFetcher.createService builds new SliceManager(ctx
     * .getOuterContext(), handler); its ServiceNotFoundException goes to onServiceNotFound and getSystemService
     * answers null.
     */
    static SliceManager fetch(Context ctx) {
        try {
            return new SliceManager(ctx, new Handler());
        } catch (ServiceManager.ServiceNotFoundException e) {
            return null;
        }
    }

    static Set<SliceSpec> set(SliceSpec... specs) {
        return new java.util.LinkedHashSet<>(Arrays.asList(specs));
    }

    /** A spec set as sorted SliceSpec.toString() texts (SliceSpec has equals but no hashCode). */
    static List<String> names(java.util.Collection<SliceSpec> specs) {
        List<String> out = new java.util.ArrayList<>();
        for (SliceSpec s : specs) out.add(String.valueOf(s));
        java.util.Collections.sort(out);
        return out;
    }

    static List<Uri> pinned(String pkg) {
        return Arrays.asList(c(() -> service.getPinnedSlices(pkg)));
    }

    static Uri u(String s) {
        return Uri.parse(s);
    }

    /** A remote-style token: records its death recipient and reports whether it is alive. */
    static class Token implements IBinder {
        IBinder.DeathRecipient recipient, unlinked;
        boolean alive = true;
        public void linkToDeath(IBinder.DeathRecipient r, int flags) throws RemoteException { recipient = r; }
        public boolean unlinkToDeath(IBinder.DeathRecipient r, int flags) { unlinked = r; return true; }
        public boolean isBinderAlive() { return alive; }
    }

    /** The adapter's pinned-state table size (each state also holds its death recipient). */
    static int pinnedStates() {
        try {
            java.lang.reflect.Field f = SliceManagerAdapter.class.getDeclaredField("mPinnedSlicesByUri");
            f.setAccessible(true);
            return ((java.util.Map<?, ?>) f.get(SliceManagerAdapter.getInstance())).size();
        } catch (ReflectiveOperationException e) {
            throw new Error("harness: mPinnedSlicesByUri", e);
        }
    }

    /**
     * The harness's summary.  "passed=N failed=0" (exit 0); "passed=N failed=1 CHECK <error>" for a failed check and
     * "passed=N failed=1 UNEXPECTED <exception>" for an exception of the code under test (exit 1); any other
     * Throwable, also a JVM error the routing code swallowed, is "passed=N failed=0 ERROR <error>" (exit 2).
     */
    /** The first throwable of any other thread: a worker's, or an uncaught one (default handler). */
    static Throwable threadFailure;

    static synchronized void threadFailed(Throwable t) {
        if (threadFailure == null) threadFailure = t;
    }

    /** A daemon thread whose throwable is captured for the summary instead of dying silently. */
    static Thread worker(Runnable body) {
        Thread thread = new Thread(() -> {
            try {
                body.run();
            } catch (Throwable t) {
                threadFailed(t);
            }
        });
        thread.setDaemon(true);
        thread.start();
        return thread;
    }

    static void join(Thread thread) {
        try {
            thread.join(5000);
        } catch (InterruptedException e) {
            throw new AssertionError(e);
        }
        check(!thread.isAlive(), "a worker did not finish");
    }

    public static void main(String[] ignored) {
        Thread.setDefaultUncaughtExceptionHandler((thread, t) -> threadFailed(t));
        Throwable failure = null;
        try {
            checks();
        } catch (Throwable t) {
            failure = t;
        }
        Throwable other;
        synchronized (Main.class) {
            other = threadFailure;
        }
        boolean otherIsJvmError = other instanceof Error && !(other instanceof AssertionError);
        if (failure == null && other != null && !otherIsJvmError) {
            // Anything else another thread threw fails the run's checks.
            failure = new AssertionError("a thread failed: " + other, other);
        }
        // A JVM error, in any thread or swallowed by the routing code, is a fault of the run and wins over a CHECK.
        Throwable fault = OHEnvironment.swallowedError;
        if (fault == null && otherIsJvmError) fault = other;
        if (fault == null && failure instanceof Error && !(failure instanceof AssertionError)) fault = failure;
        if (fault != null) {
            System.out.println("passed=" + passed + " failed=0 ERROR " + fault);
            System.exit(2);
        }
        if (failure instanceof AssertionError) {
            System.out.println("passed=" + passed + " failed=1 CHECK " + failure);
            System.exit(1);
        }
        if (failure != null) {
            System.out.println("passed=" + passed + " failed=1 UNEXPECTED " + failure);
            System.exit(1);
        }
        System.out.println("passed=" + passed + " failed=0");
    }

    static void checks() {
        ActivityThread.packageName = OWN;
        // The app's providers (its parsed manifest): the androidx slice provider, a two-authority provider, a
        // provider declared android:enabled="false", and one whose authority is not a valid PkgUser name.
        provider(OWN, "apps.r.compass.slices", true);
        provider(OWN, "apps.r.compass.fileprovider;apps.r.compass.export", true);
        provider(OWN, "apps.r.compass.legacy", false);
        provider(OWN, "apps.r.compass.slice-widgets", true);
        // Another app this process has parsed, and one it has not.
        provider(HOST, "com.example.host.data", true);
        AndroidPackageResolver.parsed.add(HOST);
        provider("com.unparsed", "com.unparsed.slices", true);
        PackageManagerAdapter.uids.put(HOST, HOST_UID);
        PackageManagerAdapter.uids.put(SHARED, UID);
        PackageManagerAdapter.packages.put(UID, new String[] {OWN});
        PackageManagerAdapter.packages.put(HOST_UID, new String[] {HOST});
        AndroidPackageResolver.levels.put(INTERNET, 0);
        grant(IAUF, false);
        grant(MSP, false);
        Context app = new Context(OWN), activity = new Context(OWN);

        // Before the route: getServiceOrThrow found nothing, the fetcher answered null, and the provider's
        // getPinnedSlices() NPE'd.
        check(OHServiceManagerSlice.lookup("slice_none") == null, "an unrouted name answers null");
        try {
            ServiceManager.getServiceOrThrow("slice_none");
            check(false, "getServiceOrThrow of an unrouted name");
        } catch (ServiceManager.ServiceNotFoundException e) {
            check("No service published for: slice_none".equals(e.getMessage()), "AOSP's not-found text: " + e.getMessage());
        }

        // The route: ServiceManager.getServiceOrThrow("slice") reaches OHServiceManager.lookupAdapter.
        IBinder binder = OHServiceManagerSlice.lookup("slice");
        service = ISliceManager.Stub.asInterface(binder);
        check(service != null && service == SliceManagerAdapter.getInstance(), "routed to SliceManagerAdapter: " + binder);
        check(ISliceManager.Stub.asInterface(OHServiceManagerSlice.lookup("slice")) == service, "Binder singleton");
        check(OHEnvironment.ensured == 2, "getAdapterBinder ensured the system context");
        check("PARTIAL Slice pins and grants are process-local; providers are not told about pins; no package has full slice access"
                .equals(AdapterLog.lines.get(0)), "PARTIAL logged once at creation: " + AdapterLog.lines);

        // apps.r.compass / com.todoist: the androidx SliceProvider.onCreate calls getPinnedSlices() during provider
        // install; nothing is pinned in a fresh process.
        SliceManager sm = fetch(app);
        check(sm != null, "getSystemService(SliceManager.class) is a SliceManager");
        List<Uri> first = sm.getPinnedSlices();
        check(first != null && first.isEmpty(), "getPinnedSlices: empty " + first);
        check(AdapterLog.routedLines.equals(List.of("slice.getPinnedSlices[DEFAULT] result=array(0) branch=PROCESS_LOCAL")),
                "routed line: " + AdapterLog.routedLines);
        check(!sm.hasSliceAccess(), "an ordinary app has no full slice access");

        // verifyCaller: AppOpsManager.checkPackage for the calling uid.
        check(pinned(SHARED).isEmpty(), "a package of the caller's uid passes");
        rejectsSecurity("Package com.example.host does not belong to 20010000", () -> c(() -> service.getPinnedSlices(HOST)));
        rejectsSecurity("Package com.nope does not belong to 20010000", () -> c(() -> service.getPinnedSlices("com.nope")));
        rejectsSecurity("Package com.example.host does not belong to 20010000", () -> c(() -> service.hasSliceAccess(HOST)));
        rejects(NullPointerException.class, null, () -> c(() -> service.getPinnedSlices(null)));

        pins(sm, fetch(activity));
        grants(sm);
        autoGrant(sm);
        systemOnly(sm);
        order();
        death();
        interleaving();
        noLeak();
        deadlock();
        nullToken();
    }

    static void pins(SliceManager sm, SliceManager other) {
        Uri nav = u(NAV);
        // Two SliceManagers (two contexts) pin with their own tokens; specs merge to the common, lower revisions.
        ok("pin", () -> sm.pinSlice(nav, set(BASIC1, LIST1)));
        check(sm.getPinnedSlices().equals(List.of(nav)), "listed without its user id: " + sm.getPinnedSlices());
        check(names(sm.getPinnedSpecs(nav)).equals(List.of("SliceSpec{androidx.slice.BASIC,1}", "SliceSpec{androidx.slice.LIST,1}")),
                "first pin's specs: " + names(sm.getPinnedSpecs(nav)));
        // The second pin offers BASIC r2 only: LIST is dropped, BASIC keeps the lower revision (r1).
        ok("second pin", () -> other.pinSlice(nav, set(BASIC2)));
        check(names(sm.getPinnedSpecs(nav)).equals(List.of("SliceSpec{androidx.slice.BASIC,1}")), "merged specs: " + names(sm.getPinnedSpecs(nav)));
        check(pinned(SHARED).isEmpty(), "pins are listed for the slice's provider package only");
        AdapterLog.routedReset();
        check(sm.getPinnedSlices().size() == 1, "one pin");
        check(AdapterLog.routedLines.equals(List.of("slice.getPinnedSlices[DEFAULT] result=array(1) branch=PROCESS_LOCAL")),
                "routed count: " + AdapterLog.routedLines);
        sm.unpinSlice(nav);
        check(sm.getPinnedSlices().equals(List.of(nav)), "the other listener keeps it pinned");
        other.unpinSlice(nav);
        check(sm.getPinnedSlices().isEmpty(), "last listener gone: unpinned");
        rejects(IllegalStateException.class, "Slice content://200@apps.r.compass.slices/navigation not pinned", () -> sm.getPinnedSpecs(nav));
        AdapterLog.last = null;
        ok("unpin of a slice not pinned", () -> sm.unpinSlice(nav));
        check("W Slice content://200@apps.r.compass.slices/navigation not pinned".equals(AdapterLog.last), "logged: " + AdapterLog.last);

        // The caller's user written out: the same pin.
        Uri navUser = u("content://200@apps.r.compass.slices/navigation");
        ok("pin with the user id", () -> sm.pinSlice(navUser, set(BASIC1)));
        check(sm.getPinnedSlices().equals(List.of(nav)), "same slice, listed without the user id");
        check(names(sm.getPinnedSpecs(nav)).equals(List.of("SliceSpec{androidx.slice.BASIC,1}")), "found without the user id");
        sm.unpinSlice(nav);
        check(sm.getPinnedSlices().isEmpty(), "unpinned without the user id");

        // A second authority of a multi-authority provider is the app's own.
        Uri export = u("content://apps.r.compass.export/today");
        ok("pin a second authority", () -> sm.pinSlice(export, set(LIST1)));
        check(sm.getPinnedSlices().equals(List.of(export)), "second authority pinned");
        sm.unpinSlice(export);
        check(sm.getPinnedSlices().isEmpty(), "second authority unpinned");

        // Binder copies: the service keeps its own array, and the caller gets its own.
        Token token = new Token();
        SliceSpec[] in = {BASIC2};
        v(() -> service.pinSlice(OWN, nav, in, token));
        in[0] = LIST1;
        SliceSpec[] out = c(() -> service.getPinnedSpecs(nav, OWN));
        check(out.length == 1 && out[0] == BASIC2, "the caller's array changed the pin: " + Arrays.toString(out));
        out[0] = LIST1;
        check(c(() -> service.getPinnedSpecs(nav, OWN))[0] == BASIC2, "the returned array is the caller's own");
        v(() -> service.unpinSlice(OWN, nav, token));
        check(sm.getPinnedSlices().isEmpty(), "token unpinned");

        // Slices the app does not own and has no grant for: AOSP's access refusal.
        for (String s : new String[] {"content://apps.r.compass.legacy/x", "content://com.example.host.data/x",
                "content://com.unparsed.slices/x", "content://300@apps.r.compass.slices/navigation"}) {
            rejectsSecurity("Access to slice " + s + " is required", () -> sm.pinSlice(u(s), set(BASIC1)));
            rejectsSecurity("Access to slice " + s + " is required", () -> sm.getPinnedSpecs(u(s)));
            rejectsSecurity("Access to slice " + s + " is required", () -> sm.unpinSlice(u(s)));
        }
        // AOSP checks the grant table first, whose PkgUser rejects an authority that is not a valid name.
        rejects(IllegalArgumentException.class, "bad character '-'", () -> sm.pinSlice(u("content://apps.r.compass.slice-widgets/today"), set(BASIC1)));
        AndroidPackageResolver.staleAuthority = nav.getAuthority();
        try {
            rejectsSecurity("Access to slice " + nav + " is required", () -> sm.pinSlice(nav, set(BASIC1)));
        } finally {
            AndroidPackageResolver.staleAuthority = null;
        }
        check(sm.getPinnedSlices().isEmpty(), "refused pins left nothing");
        check(AndroidPackageResolver.parsed.contains(OWN), "the own manifest was read for the own authority");
    }

    static void grants(SliceManager sm) {
        Uri nav = u(NAV);
        Uri settings = u(NAV + "/settings");
        // A host app binds the slice; the provider checks its access (SliceProvider -> enforceSlicePermission).
        check(sm.checkSlicePermission(settings, HOST_PID, HOST_UID) == -1, "no grant yet");
        rejectsSecurity("User 20010042 does not have slice permission for " + NAV + ".", () -> sm.enforceSlicePermission(nav, HOST_PID, HOST_UID, null));
        ok("the app's own uid is not checked", () -> sm.enforceSlicePermission(nav, PID, UID, null));
        ok("grant", () -> sm.grantSlicePermission(HOST, nav));
        check(sm.checkSlicePermission(settings, HOST_PID, HOST_UID) == 0, "a granted path covers the paths under it");
        check(sm.checkSlicePermission(nav, HOST_PID, HOST_UID) == 0, "the granted path itself");
        ok("enforce", () -> sm.enforceSlicePermission(settings, HOST_PID, HOST_UID, null));
        check(sm.checkSlicePermission(u("content://apps.r.compass.slices/other"), HOST_PID, HOST_UID) == -1, "another path");
        check(sm.checkSlicePermission(u("content://apps.r.compass.slices/navigationx"), HOST_PID, HOST_UID) == -1, "segments, not text prefixes");
        check(sm.checkSlicePermission(u("content://apps.r.compass.export/navigation"), HOST_PID, HOST_UID) == -1, "another authority");
        check(sm.checkSlicePermission(u("http://apps.r.compass.slices/navigation"), HOST_PID, HOST_UID) == -1, "not a content Uri");
        check(sm.checkSlicePermission(nav, PID, UID) == -1, "the grant is the host's, not the provider uid's");
        AdapterLog.last = null;
        check(sm.checkSlicePermission(nav, 1, 20010777) == -1, "a uid the adapter cannot resolve is denied");
        check("PARTIAL checkSlicePermission: packages of uid 20010777 unknown -> denied".equals(AdapterLog.last), "[PARTIAL] logged: " + AdapterLog.last);
        rejects(IllegalArgumentException.class, "bad character '-'",
                () -> sm.checkSlicePermission(u("content://apps.r.compass.slice-widgets/today"), HOST_PID, HOST_UID));

        // Revoking removes the granted paths under the revoked one; a broader grant survives a narrower revoke.
        ok("revoke narrower", () -> sm.revokeSlicePermission(HOST, u(NAV + "/settings")));
        check(sm.checkSlicePermission(u(NAV + "/settings/units"), HOST_PID, HOST_UID) == 0, "broader grant kept");
        ok("revoke the provider root", () -> sm.revokeSlicePermission(HOST, u("content://apps.r.compass.slices")));
        check(sm.checkSlicePermission(settings, HOST_PID, HOST_UID) == -1, "revoked");
        // A narrower grant is replaced by a broader one; revoking the broader one leaves nothing.
        ok("grant narrower", () -> sm.grantSlicePermission(HOST, settings));
        check(sm.checkSlicePermission(nav, HOST_PID, HOST_UID) == -1, "a narrower grant does not cover its parent");
        ok("grant broader", () -> sm.grantSlicePermission(HOST, nav));
        ok("revoke broader", () -> sm.revokeSlicePermission(HOST, nav));
        check(sm.checkSlicePermission(settings, HOST_PID, HOST_UID) == -1, "the replaced narrower grant is gone too");

        // A grant to a package of this uid gives it access to pin the app's slice (AOSP enforceAccess).
        Token token = new Token();
        rejectsSecurity("Access to slice " + NAV + " is required", () -> v(() -> service.pinSlice(SHARED, nav, new SliceSpec[] {BASIC1}, token)));
        ok("grant the sibling", () -> sm.grantSlicePermission(SHARED, nav));
        ok("granted sibling pins", () -> v(() -> service.pinSlice(SHARED, nav, new SliceSpec[] {BASIC1}, token)));
        check(sm.getPinnedSlices().equals(List.of(nav)) && pinned(SHARED).isEmpty(), "listed for the provider package");
        ok("granted sibling unpins", () -> v(() -> service.unpinSlice(SHARED, nav, token)));
        ok("revoke the sibling", () -> sm.revokeSlicePermission(SHARED, nav));
        check(sm.getPinnedSlices().isEmpty(), "unpinned");

        // enforceOwner: only the slice's own provider package grants or revokes.
        for (String s : new String[] {"content://com.example.host.data/x", "content://com.unparsed.slices/x",
                "content://apps.r.compass.legacy/x", "content://300@apps.r.compass.slices/navigation"}) {
            rejectsSecurity("Caller must own " + s, () -> sm.grantSlicePermission(HOST, u(s)));
            rejectsSecurity("Caller must own " + s, () -> sm.revokeSlicePermission(HOST, u(s)));
        }
        // PkgUser names: the target package and the raw authority (a written-out user id is not a valid name).
        rejects(IllegalArgumentException.class, "bad character ' '", () -> sm.grantSlicePermission("com.example host", nav));
        rejects(IllegalArgumentException.class, "bad character ' '", () -> sm.revokeSlicePermission("com.example host", nav));
        rejects(NullPointerException.class, null, () -> sm.grantSlicePermission(null, nav));
        rejects(IllegalArgumentException.class, "bad character '2'", () -> sm.grantSlicePermission(HOST, u("content://200@apps.r.compass.slices/navigation")));
        check(sm.checkSlicePermission(nav, HOST_PID, HOST_UID) == -1, "refused grants left nothing");
    }

    static void autoGrant(SliceManager sm) {
        Uri nav = u(NAV);
        Uri other = u("content://apps.r.compass.slices/other");
        request(INTERNET, true);
        // Another uid: its permissions are not known here ([PARTIAL]): denied, nothing granted.
        check(c(() -> service.checkSlicePermission(nav, OWN, HOST_PID, HOST_UID, new String[] {INTERNET})) == -1, "host's permission unknown");
        check(sm.checkSlicePermission(nav, HOST_PID, HOST_UID) == -1, "nothing granted to the host");
        // No auto-grant list, or no calling package: no auto-grant path.
        check(c(() -> service.checkSlicePermission(nav, null, PID, UID, new String[] {INTERNET})) == -1, "no calling package");
        // This uid: CAMERA is not requested; READ_EXTERNAL_STORAGE is requested with only the first of its OH grants;
        // INTERNET (normal, requested) is held.
        request(RES, true);
        AppOpsManagerAdapter.granted.add(PermissionMapper.mapToOHAll(RES)[0]);
        check(PermissionMapper.mapToOHAll(RES).length == 2, "the real mapper needs two OH grants for READ_EXTERNAL_STORAGE");
        check(c(() -> service.checkSlicePermission(other, OWN, PID, UID, new String[] {CAMERA, RES})) == -1, "held by neither");
        check(c(() -> service.checkSlicePermission(other, OWN, PID, UID, null)) == -1, "nothing granted");
        check(c(() -> service.checkSlicePermission(other, OWN, PID, UID, new String[] {CAMERA, INTERNET})) == 0, "auto-granted");
        check(c(() -> service.checkSlicePermission(other, OWN, PID, UID, null)) == 0, "the auto-grant was recorded");
        check(sm.checkSlicePermission(nav, PID, UID) == -1, "for that path only");
        rejects(IllegalArgumentException.class, "permission is null",
                () -> c(() -> service.checkSlicePermission(nav, OWN, PID, UID, new String[] {null})));
        // An unrequested permission is not held whatever its OH grant; nor is a pseudo-mapped one.
        request(INTERNET, false);
        for (String oh : PermissionMapper.mapToOHAll(INTERNET)) AppOpsManagerAdapter.granted.add(oh);
        check(c(() -> service.checkSlicePermission(nav, OWN, PID, UID, new String[] {INTERNET})) == -1, "unrequested");
        request(INTERNET, true);
        List<String> manifest = AndroidPackageResolver.requested.remove(OWN);
        check(c(() -> service.checkSlicePermission(nav, OWN, PID, UID, new String[] {INTERNET})) == -1, "an unparsed manifest grants nothing");
        AndroidPackageResolver.requested.put(OWN, manifest);
        request(INTERNET, false);
        testRow(MSP, null);
        request(MSP, true);
        check(PermissionMapper.isPseudo(PermissionMapper.mapToOHAll(MSP)[0]), "production leaves MANAGE_SLICE_PERMISSIONS unmapped");
        AppOpsManagerAdapter.granted.add(PermissionMapper.mapToOHAll(MSP)[0]);
        check(c(() -> service.checkSlicePermission(nav, OWN, PID, UID, new String[] {MSP})) == -1, "pseudo mapping");
        rejectsSecurity("Slice granting requires MANAGE_SLICE_PERMISSIONS: Neither user 20010000 nor current process has " + MSP + ".",
                () -> sm.grantPermissionFromUser(nav, HOST, false));
        grant(MSP, false);
        grant(RES, false);
    }

    static void systemOnly(SliceManager sm) {
        Uri nav = u(NAV);
        rejectsSecurity("Slice granting requires MANAGE_SLICE_PERMISSIONS: Neither user 20010000 nor current process has " + MSP + ".",
                () -> sm.grantPermissionFromUser(nav, HOST, true));
        // An OH grant without the manifest request is not held.
        ohGrant(MSP, true);
        rejectsSecurity("Slice granting requires MANAGE_SLICE_PERMISSIONS: Neither user 20010000 nor current process has " + MSP + ".",
                () -> sm.grantPermissionFromUser(nav, HOST, true));
        // A holder is not an ordinary app: deferred, never a fake grant.
        grant(MSP, true);
        AdapterLog.last = null;
        rejectsSecurity("grantPermissionFromUser requires the Android slice service", () -> sm.grantPermissionFromUser(nav, HOST, true));
        check("DEFERRED grantPermissionFromUser requires the Android slice service".equals(AdapterLog.last), "deferred WARN");
        check(sm.checkSlicePermission(nav, HOST_PID, HOST_UID) == -1, "nothing granted");
        grant(MSP, false);
        rejectsSecurity("Caller must be system", () -> c(() -> service.getBackupPayload(0)));
        rejectsSecurity("Caller must be system", () -> v(() -> service.applyRestore(new byte[0], 0)));
        rejectsSecurity("Caller must be system", () -> v(() -> service.applyRestore(null, 0)));
    }

    /** Where AOSP orders two checks, a caller failing both gets AOSP's first exception. */
    static void order() {
        Token token = new Token();
        Uri legacy = u("content://apps.r.compass.legacy/x");
        Uri host = u("content://com.example.host.data/x");
        String notHost = "Package com.example.host does not belong to 20010000";
        // verifyCaller before enforceAccess (pin, unpin, specs).
        rejectsSecurity(notHost, () -> v(() -> service.pinSlice(HOST, legacy, new SliceSpec[] {BASIC1}, token)));
        rejectsSecurity(notHost, () -> v(() -> service.unpinSlice(HOST, legacy, token)));
        rejectsSecurity(notHost, () -> c(() -> service.getPinnedSpecs(legacy, HOST)));
        // enforceAccess before "not pinned".
        rejectsSecurity("Access to slice " + legacy + " is required", () -> c(() -> service.getPinnedSpecs(legacy, OWN)));
        // The access check before the cross-user check, also for a holder of INTERACT_ACROSS_USERS_FULL.
        Uri otherUser = u("content://300@apps.r.compass.slices/navigation");
        rejectsSecurity("Access to slice " + otherUser + " is required", () -> v(() -> service.pinSlice(OWN, otherUser, new SliceSpec[] {BASIC1}, token)));
        grant(IAUF, true);
        rejectsSecurity("Access to slice " + otherUser + " is required", () -> v(() -> service.pinSlice(OWN, otherUser, new SliceSpec[] {BASIC1}, token)));
        grant(IAUF, false);
        // verifyCaller before enforceOwner (grant, revoke).
        rejectsSecurity(notHost, () -> v(() -> service.grantSlicePermission(HOST, OWN, legacy)));
        rejectsSecurity(notHost, () -> v(() -> service.revokeSlicePermission(HOST, OWN, legacy)));
        // enforceOwner before the target package's name.
        rejectsSecurity("Caller must own " + legacy, () -> v(() -> service.grantSlicePermission(OWN, "bad name", legacy)));
        // checkSlicePermission's auto-grant: enforceOwner before verifyCaller, verifyCaller before the permissions.
        rejectsSecurity("Caller must own content://apps.r.compass.slices/other",
                () -> c(() -> service.checkSlicePermission(u("content://apps.r.compass.slices/other"), HOST, HOST_PID, HOST_UID, new String[] {null})));
        rejectsSecurity(notHost, () -> c(() -> service.checkSlicePermission(host, HOST, HOST_PID, HOST_UID, new String[] {null})));
        // The grant table before the auto-grant path.
        rejects(IllegalArgumentException.class, "bad character '-'",
                () -> c(() -> service.checkSlicePermission(u("content://apps.r.compass.slice-widgets/x"), HOST, HOST_PID, HOST_UID, new String[] {null})));
        // grantPermissionFromUser: verifyCaller before the permission.
        rejectsSecurity(notHost, () -> v(() -> service.grantPermissionFromUser(u(NAV), HOST, HOST, true)));
        check(pinned(OWN).isEmpty(), "refused calls changed nothing");
    }

    /** A token whose linkToDeath stops until released: the pin is inside PinnedSliceState.pin. */
    static final class Gate extends Token {
        final java.util.concurrent.CountDownLatch entered = new java.util.concurrent.CountDownLatch(1);
        final java.util.concurrent.CountDownLatch release = new java.util.concurrent.CountDownLatch(1);
        public void linkToDeath(IBinder.DeathRecipient r, int flags) throws RemoteException {
            super.linkToDeath(r, flags);
            entered.countDown();
            try {
                if (!release.await(5, java.util.concurrent.TimeUnit.SECONDS)) throw new AssertionError("gate never released");
            } catch (InterruptedException e) {
                throw new AssertionError(e);
            }
        }
    }

    /**
     * PinnedSliceState.pin records the listener, links the token and merges the specs in one critical section, so
     * another thread sees either none or all of it.  B's pin is held inside linkToDeath while another thread reads
     * the specs: the read waits, then sees B's listener and specs together.
     */
    static void interleaving() {
        Uri nav = u(NAV);
        Token a = new Token();
        Gate b = new Gate();
        v(() -> service.pinSlice(OWN, nav, new SliceSpec[] {BASIC1, LIST1}, a));
        Thread pinB = worker(() -> v(() -> service.pinSlice(OWN, nav, new SliceSpec[] {BASIC1}, b)));
        java.util.concurrent.CountDownLatch readDone = new java.util.concurrent.CountDownLatch(1);
        java.util.concurrent.atomic.AtomicReference<SliceSpec[]> seen = new java.util.concurrent.atomic.AtomicReference<>();
        try {
            check(b.entered.await(5, java.util.concurrent.TimeUnit.SECONDS), "B reached linkToDeath");
            Thread reader = worker(() -> {
                seen.set(c(() -> service.getPinnedSpecs(nav, OWN)));
                readDone.countDown();
            });
            check(!readDone.await(1, java.util.concurrent.TimeUnit.SECONDS),
                    "a reader got through while B's pin was inside its critical section: " + Arrays.toString(seen.get()));
            b.release.countDown();
            join(pinB);
            join(reader);
        } catch (InterruptedException e) {
            throw new AssertionError(e);
        }
        check(names(Arrays.asList(seen.get())).equals(List.of("SliceSpec{androidx.slice.BASIC,1}")), "the reader saw B's pin whole");
        v(() -> service.unpinSlice(OWN, nav, b));
        check(pinned(OWN).equals(List.of(nav)), "A keeps the slice pinned");
        v(() -> service.unpinSlice(OWN, nav, a));
        check(pinned(OWN).isEmpty() && pinnedStates() == 0, "unpinned, no state left");
    }

    /** PinnedSliceState.handleRecheckListeners: a dead token's pin goes away with the last listener. */
    static void death() {
        Uri nav = u(NAV);
        Token dying = new Token(), living = new Token();
        v(() -> service.pinSlice(OWN, nav, new SliceSpec[] {BASIC1}, dying));
        v(() -> service.pinSlice(OWN, nav, new SliceSpec[] {BASIC1}, living));
        check(dying.recipient != null && dying.recipient == living.recipient, "one death recipient per pinned slice");
        dying.alive = false;
        dying.recipient.binderDied();
        check(pinned(OWN).equals(List.of(nav)), "a living listener keeps the pin");
        v(() -> service.unpinSlice(OWN, nav, dying));
        check(pinned(OWN).equals(List.of(nav)), "the dead token was already gone; the living one keeps the pin");
        living.alive = false;
        living.recipient.binderDied();
        check(pinned(OWN).isEmpty() && pinnedStates() == 0, "the last listener died after its link: no stale pin");
        rejects(IllegalStateException.class, "Slice content://200@apps.r.compass.slices/navigation not pinned", () -> c(() -> service.getPinnedSpecs(nav, OWN)));
        // A token already dead when linked (RemoteException): AOSP ignores it and keeps the listener.
        Token gone = new Token() {
            public void linkToDeath(IBinder.DeathRecipient r, int flags) throws RemoteException {
                super.linkToDeath(r, flags);
                throw new RemoteException();
            }
        };
        v(() -> service.pinSlice(OWN, nav, new SliceSpec[] {BASIC1}, gone));
        check(pinned(OWN).equals(List.of(nav)), "a dead token's pin is recorded");
        v(() -> service.unpinSlice(OWN, nav, gone));
        check(pinned(OWN).isEmpty() && pinnedStates() == 0, "and unpinned");
    }

    /** The pinned state holds its death recipient: unpinning N slices leaves no state and every token unlinked. */
    static void noLeak() {
        List<Token> tokens = new java.util.ArrayList<>();
        for (int i = 0; i < 20; i++) {
            Token token = new Token();
            tokens.add(token);
            Uri item = u(NAV + "/item" + i);
            v(() -> service.pinSlice(OWN, item, new SliceSpec[] {BASIC1}, token));
        }
        check(pinnedStates() == 20, "20 pinned states: " + pinnedStates());
        for (int i = 0; i < 20; i++) {
            Token token = tokens.get(i);
            Uri item = u(NAV + "/item" + i);
            v(() -> service.unpinSlice(OWN, item, token));
            check(token.unlinked != null && token.unlinked == token.recipient, "unlinked from the recipient it was linked to");
        }
        check(pinnedStates() == 0 && pinned(OWN).isEmpty(), "no state or recipient left: " + pinnedStates());
    }

    /** isBinderAlive needs another thread to get through the adapter: never called under its lock. */
    static final class Probe extends Token {
        int calls, stuck;
        void probe() {
            calls++;
            Thread worker = worker(() -> SliceManagerAdapter.getInstance().getPinnedSlices(OWN));
            try {
                worker.join(2000);
            } catch (InterruptedException e) {
                throw new AssertionError(e);
            }
            if (worker.isAlive()) stuck++;
        }
        public boolean isBinderAlive() { probe(); return alive; }
    }

    static void deadlock() {
        Uri nav = u(NAV);
        Probe probe = new Probe();
        v(() -> service.pinSlice(OWN, nav, new SliceSpec[] {BASIC1}, probe));
        probe.alive = false;
        probe.recipient.binderDied();
        check(probe.calls == 1, "the liveness recheck reached the token: " + probe.calls);
        check(probe.stuck == 0, "isBinderAlive was called under the adapter's lock");
        check(pinned(OWN).isEmpty(), "dead probe unpinned");
    }

    /** A null token: AOSP records the listener, then linkToDeath NPEs; the pin stays, its specs never merged. */
    static void nullToken() {
        Uri today = u("content://apps.r.compass.slices/today");
        rejects(NullPointerException.class, null, () -> v(() -> service.pinSlice(OWN, today, new SliceSpec[] {BASIC1}, null)));
        check(pinned(OWN).equals(List.of(today)), "the pin recorded before the NPE stays");
        check(c(() -> service.getPinnedSpecs(today, OWN)) == null, "its specs were never merged");
        rejects(NullPointerException.class, null, () -> v(() -> service.unpinSlice(OWN, today, null)));
        check(pinned(OWN).equals(List.of(today)), "unpin with a null token NPEs before removing anything");
        // The null listener AOSP recorded keeps the state alive past a real token's pin and unpin.
        Token token = new Token();
        v(() -> service.pinSlice(OWN, today, new SliceSpec[] {BASIC1}, token));
        v(() -> service.unpinSlice(OWN, today, token));
        check(pinned(OWN).equals(List.of(today)), "the null listener still holds the pin");
    }

    interface Call<T> { T run() throws RemoteException; }
    interface VoidCall { void run() throws RemoteException; }

    static void v(VoidCall call) {
        try {
            call.run();
        } catch (RemoteException e) {
            throw new AssertionError("RemoteException from an in-process call", e);
        }
    }

    static <T> T c(Call<T> call) {
        try {
            return call.run();
        } catch (RemoteException e) {
            throw new AssertionError("RemoteException from an in-process call", e);
        }
    }
}
'''

A = ADAPTER
R = ROUTE
MUTATIONS = [
    # getPinnedSlices (the apps' call).
    ('getPinnedSlices returns null', A, 'return ret.toArray(new Uri[ret.size()]);', 'return null;'),
    ('getPinnedSlices without verifyCaller', A, '    public Uri[] getPinnedSlices(String pkg) {\n        verifyCaller(pkg);\n',
     '    public Uri[] getPinnedSlices(String pkg) {\n'),
    ('pins of every provider package listed', A, 'if (Objects.equals(pkg, state.mPkg)) {', 'if (true) {'),
    ('listed with the user id', A, 'ret.add(ContentProvider.getUriWithoutUserId(uri));', 'ret.add(uri);'),
    ('routed line counts 0', A, '"array", ret.size())', '"array", 0)'),
    # verifyCaller and the caller's identity.
    ('foreign package accepted', A, 'return PackageManagerAdapter.getInstance().getPackageUid(packageName, 0, callingUserId()) == callingUid();',
     'return true;'),
    ('package of the caller uid refused', A, 'return PackageManagerAdapter.getInstance().getPackageUid(packageName, 0, callingUserId()) == callingUid();',
     'return false;'),
    ('caller is the binder calling uid', A, '        return Process.myUid();', '        return android.os.Binder.getCallingUid();'),
    # pinSlice.
    ('pin without enforceAccess', A, '        verifyCaller(pkg);\n        enforceAccess(pkg, uri);\n        int user = callingUserId();\n',
     '        verifyCaller(pkg);\n        int user = callingUserId();\n'),
    ('pin key without the user id', A, '        uri = ContentProvider.maybeAddUserId(uri, user);\n        String slicePkg', '        String slicePkg'),
    ('merge keeps the higher revision', A, 'if (other.getRevision() < s.getRevision()) {', 'if (other.getRevision() > s.getRevision()) {'),
    ('merge keeps unmatched types', A, 'if (other == null) return null;', 'if (other == null) return s;'),
    ('second pin replaces the specs', A, '            if (mSupportedSpecs == null) {\n                mSupportedSpecs = supportedSpecs;',
     '            if (true) {\n                mSupportedSpecs = supportedSpecs;'),
    ('input array kept', A, 'SliceSpec[] supported = specs == null ? null : specs.clone();', 'SliceSpec[] supported = specs;'),
    # unpinSlice.
    ('unpin of a slice not pinned throws', A, '            AdapterLog.w(TAG, String.format("Slice %s not pinned", uri.toString()));\n            return;',
     '            throw new IllegalStateException(String.format("Slice %s not pinned", uri.toString()));'),
    # getPinnedSpecs.
    ('specs of an unpinned slice', A, 'throw new IllegalStateException(String.format("Slice %s not pinned", uri.toString()));\n        }\n        // Binder hands the caller',
     'return new SliceSpec[0];\n        }\n        // Binder hands the caller'),
    ('specs without enforceAccess', A, 'enforceAccess(pkg, uri);\n        uri = ContentProvider.maybeAddUserId(uri, callingUserId());\n        PinnedSlice slice;\n        SliceSpec[]',
     'uri = ContentProvider.maybeAddUserId(uri, callingUserId());\n        PinnedSlice slice;\n        SliceSpec[]'),
    ('output array shared', A, 'return specs == null ? null : specs.clone();', 'return specs;'),
    # hasSliceAccess.
    ('full slice access', A, 'private static boolean hasFullSliceAccess(String pkg, int userId) {\n        return false;',
     'private static boolean hasFullSliceAccess(String pkg, int userId) {\n        return true;'),
    ('hasSliceAccess without verifyCaller', A, '    public boolean hasSliceAccess(String pkg) {\n        verifyCaller(pkg);\n',
     '    public boolean hasSliceAccess(String pkg) {\n'),
    # Access, owner, provider lookup.
    ('access check ignores the provider', A, 'if (!Objects.equals(pkg, getProviderPkg(uri, userId))) {', 'if (false) {'),
    ('every pin refused', A, 'if (!Objects.equals(pkg, getProviderPkg(uri, userId))) {', 'if (true) {'),
    ('access ignores grants', A, 'if (checkAccess(pkg, uri, callingUid(), callingPid()) != PERMISSION_GRANTED) {', 'if (true) {'),
    ('owner check dropped', A, 'if (!Objects.equals(getProviderPkg(uri, user), pkg) || pkg == null) {', 'if (pkg == null) {'),
    ('another user resolves', A, 'if (authority == null || userId != callingUserId()) {', 'if (authority == null) {'),
    ('disabled own provider resolves', A, 'return AndroidPackageResolver.isEnabledNow(mine) ? mine.packageName : null;', 'return mine.packageName;'),
    ('own manifest not read', A, 'ProviderInfo mine = own == null ? null : AndroidPackageResolver.findDeclaredProvider(own, authority);',
     'ProviderInfo mine = null;'),
    ('other packages never resolve', A, 'return other == null ? null : other.packageName;', 'return null;'),
    # Grants.
    ('grant not recorded', A, '            paths.add(pathSegs);\n', ''),
    ('grant to the provider instead of the target', A, 'grantSliceAccess(toPkg, user, pkg, user, uri);', 'grantSliceAccess(pkg, user, pkg, user, uri);'),
    ('grant without enforceOwner', A, '        int user = callingUserId();\n        enforceOwner(pkg, uri, user);\n        grantSliceAccess',
     '        int user = callingUserId();\n        grantSliceAccess'),
    ('revoke without enforceOwner', A, '        enforceOwner(pkg, uri, user);\n        revokeSliceAccess', '        revokeSliceAccess'),
    ('grant without verifyCaller', A, '    public void grantSlicePermission(String pkg, String toPkg, Uri uri) {\n        verifyCaller(pkg);\n',
     '    public void grantSlicePermission(String pkg, String toPkg, Uri uri) {\n'),
    ('revoke removes nothing', A, '                if (isPathPrefixMatch(pathSegs, paths.get(i))) {', '                if (false) {'),
    ('revoke removes the broader grant', A, '                if (isPathPrefixMatch(pathSegs, paths.get(i))) {',
     '                if (isPathPrefixMatch(paths.get(i), pathSegs)) {'),
    ('prefix match on text', A, 'if (!Objects.equals(path[i], prefix[i])) {', 'if (!path[i].startsWith(prefix[i])) {'),
    ('prefix longer than the path', A, '        if (path.length < prefixSize) return false;\n', ''),
    ('scheme ignored', A, '        if (!Objects.equals(ContentResolver.SCHEME_CONTENT, bare.getScheme())) return false;\n', ''),
    ('PkgUser not validated', A, '            if (!TextUtils.isEmpty(error)) {\n                throw new IllegalArgumentException(error);',
     '            if (false) {\n                throw new IllegalArgumentException(error);'),
    ('grant looked up under another user', A, 'PkgUser authority = new PkgUser(bare.getAuthority(), providerUserId);',
     'PkgUser authority = new PkgUser(bare.getAuthority(), 0);'),
    # checkSlicePermission.
    ('unknown uid granted', A, '                return PERMISSION_DENIED;\n            }\n            for (String p : packages) {',
     '                return PERMISSION_GRANTED;\n            }\n            for (String p : packages) {'),
    ('check skips the grant table', A, '        if (hasSliceGrant(pkg, userId, uri)) {\n            return PERMISSION_GRANTED;\n        }\n', ''),
    ('auto-grant without enforceOwner', A, '            enforceOwner(callingPkg, uri, userId);\n            verifyCaller(callingPkg);\n',
     '            verifyCaller(callingPkg);\n'),
    ('auto-grant without verifyCaller', A, '            enforceOwner(callingPkg, uri, userId);\n            verifyCaller(callingPkg);\n',
     '            enforceOwner(callingPkg, uri, userId);\n'),
    ("another uid holds this process's permissions", A, 'return uid == callingUid() && hasPermission(permission);', 'return hasPermission(permission);'),
    ('null permission accepted', A, '        if (permission == null) {\n            throw new IllegalArgumentException("permission is null");\n        }\n', ''),
    ('auto-grant not recorded', A, '                    grantSliceAccess(pkg, userId, providerPkg, providerUser, uri);\n                    return PERMISSION_GRANTED;',
     '                    return PERMISSION_GRANTED;'),
    ('auto-grant without a calling package', A, 'if (autoGrantPermissions != null && callingPkg != null) {', 'if (autoGrantPermissions != null) {'),
    # grantPermissionFromUser and backup.
    ('grantPermissionFromUser without the permission check', A,
     '        enforceCallingOrSelfPermission(MANAGE_SLICE_PERMISSIONS, "Slice granting requires MANAGE_SLICE_PERMISSIONS");\n', ''),
    ('grantPermissionFromUser without verifyCaller', A,
     '    public void grantPermissionFromUser(Uri uri, String pkg, String callingPkg, boolean allSlices) {\n        verifyCaller(callingPkg);\n',
     '    public void grantPermissionFromUser(Uri uri, String pkg, String callingPkg, boolean allSlices) {\n'),
    ('enforce text names the pid', A, '": Neither user " + callingUid()', '": Neither user " + callingPid()'),
    ('backup payload for an app', A, 'public byte[] getBackupPayload(int user) {\n        if (callingUid() != Process.SYSTEM_UID) {',
     'public byte[] getBackupPayload(int user) {\n        if (false) {'),
    ('restore for an app', A, 'public void applyRestore(byte[] payload, int user) {\n        if (callingUid() != Process.SYSTEM_UID) {',
     'public void applyRestore(byte[] payload, int user) {\n        if (false) {'),
    # The permission helper.
    ('unrequested permission granted', A, '        if (requested == null || !requested.contains(permission)) {\n            return false;\n        }\n',
     '        if (requested == null) {\n            return false;\n        }\n'),
    ('unparsed manifest grants', A, '        if (requested == null || !requested.contains(permission)) {',
     '        if (requested != null && !requested.contains(permission)) {'),
    ('only the first mapped permission verified', A, 'for (String oh : mapped) {', 'for (String oh : new String[] {mapped[0]}) {'),
    ('normal level ignored', A, '== PermissionInfo.PROTECTION_NORMAL) {', '== -1) {'),
    ('pseudo mapping granted', A, 'if (PermissionMapper.isPseudo(oh)\n                    || ', 'if ('),
    ('normal permission from PM', A,
     '        if (requested == null || !requested.contains(permission)) {\n            return false;\n        }\n'
     '        Integer level = AndroidPackageResolver.frameworkPermissionLevels().get(permission);\n'
     '        if (level != null && (level & PermissionInfo.PROTECTION_MASK_BASE) == PermissionInfo.PROTECTION_NORMAL) {\n'
     '            return true;\n',
     '        Integer level = AndroidPackageResolver.frameworkPermissionLevels().get(permission);\n'
     '        if (level != null && (level & PermissionInfo.PROTECTION_MASK_BASE) == PermissionInfo.PROTECTION_NORMAL) {\n'
     '            return own != null && PackageManagerAdapter.getInstance().checkPermission(permission, own,\n'
     '                    callingUserId()) == PERMISSION_GRANTED;\n'),
    # Token death.
    ('dead tokens not dropped', A, '                if (!token.isBinderAlive()) {', '                if (false) {'),
    ('death removes no pin', A, '                if (mListeners.isEmpty() && mPinnedSlicesByUri.get(mUri) == this) {', '                if (false) {'),
    # Never call the caller's token under mLock.
    ('isBinderAlive under the lock', A,
     '            List<IBinder> dead = new ArrayList<>();\n            for (IBinder token : tokens) {\n                if (!token.isBinderAlive()) {\n'
     '                    dead.add(token);\n                }\n            }\n',
     '            List<IBinder> dead = new ArrayList<>();\n            synchronized (mLock) {\n                for (IBinder token : tokens) {\n'
     '                    if (!token.isBinderAlive()) {\n                        dead.add(token);\n                    }\n                }\n            }\n'),
    # The route (OHServiceManager.lookupAdapter).
    ('route returns null', R, '                return getAdapterBinder("adapter.slice.SliceManagerAdapter");',
     '                return null; // return getAdapterBinder("adapter.slice.SliceManagerAdapter");'),
    ('route commented out', R, '            case "slice":\n                return getAdapterBinder("adapter.slice.SliceManagerAdapter");',
     '            // case "slice":\n            //     return getAdapterBinder("adapter.slice.SliceManagerAdapter");'),
    # Check order: each pair AOSP orders, swapped.
    ('pin: access before verifyCaller', A, '        verifyCaller(pkg);\n        enforceAccess(pkg, uri);\n        int user = callingUserId();',
     '        enforceAccess(pkg, uri);\n        verifyCaller(pkg);\n        int user = callingUserId();'),
    ('specs: access before verifyCaller', A,
     '        verifyCaller(pkg);\n        enforceAccess(pkg, uri);\n        uri = ContentProvider.maybeAddUserId(uri, callingUserId());\n        PinnedSlice slice;\n        SliceSpec[]',
     '        enforceAccess(pkg, uri);\n        verifyCaller(pkg);\n        uri = ContentProvider.maybeAddUserId(uri, callingUserId());\n        PinnedSlice slice;\n        SliceSpec[]'),
    ('specs: not pinned before access', A,
     'enforceAccess(pkg, uri);\n        uri = ContentProvider.maybeAddUserId(uri, callingUserId());\n        PinnedSlice slice;\n        SliceSpec[] specs = null;',
     'Uri raw = uri;\n        uri = ContentProvider.maybeAddUserId(uri, callingUserId());\n'
     '        if (mPinnedSlicesByUri.get(uri) == null) throw new IllegalStateException(String.format("Slice %s not pinned", uri.toString()));\n'
     '        enforceAccess(pkg, raw);\n        PinnedSlice slice;\n        SliceSpec[] specs = null;'),
    ('access: cross-user before access', A, '    private void enforceAccess(String pkg, Uri uri) {\n        if (checkAccess',
     '    private void enforceAccess(String pkg, Uri uri) {\n        enforceCrossUser(pkg, uri);\n        if (checkAccess'),
    ('grant: owner before verifyCaller', A,
     '        verifyCaller(pkg);\n        int user = callingUserId();\n        enforceOwner(pkg, uri, user);\n        grantSliceAccess',
     '        int user = callingUserId();\n        enforceOwner(pkg, uri, user);\n        verifyCaller(pkg);\n        grantSliceAccess'),
    ('revoke: owner before verifyCaller', A,
     '        verifyCaller(pkg);\n        int user = callingUserId();\n        enforceOwner(pkg, uri, user);\n        revokeSliceAccess',
     '        int user = callingUserId();\n        enforceOwner(pkg, uri, user);\n        verifyCaller(pkg);\n        revokeSliceAccess'),
    ('grant: target name before owner', A, '        enforceOwner(pkg, uri, user);\n        grantSliceAccess(toPkg',
     '        new PkgUser(toPkg, user);\n        enforceOwner(pkg, uri, user);\n        grantSliceAccess(toPkg'),
    ('auto-grant: verifyCaller before owner', A, '            enforceOwner(callingPkg, uri, userId);\n            verifyCaller(callingPkg);\n',
     '            verifyCaller(callingPkg);\n            enforceOwner(callingPkg, uri, userId);\n'),
    ('check: owner before the grant table', A,
     '        if (hasSliceGrant(pkg, userId, uri)) {\n            return PERMISSION_GRANTED;\n        }\n        if (autoGrantPermissions != null && callingPkg != null) {\n',
     '        if (autoGrantPermissions != null && callingPkg != null) {\n            enforceOwner(callingPkg, uri, userId);\n        }\n'
     '        if (hasSliceGrant(pkg, userId, uri)) {\n            return PERMISSION_GRANTED;\n        }\n        if (autoGrantPermissions != null && callingPkg != null) {\n'),
    ('grantPermissionFromUser: permission before verifyCaller', A,
     '        verifyCaller(callingPkg);\n        enforceCallingOrSelfPermission(MANAGE_SLICE_PERMISSIONS, "Slice granting requires MANAGE_SLICE_PERMISSIONS");\n',
     '        enforceCallingOrSelfPermission(MANAGE_SLICE_PERMISSIONS, "Slice granting requires MANAGE_SLICE_PERMISSIONS");\n        verifyCaller(callingPkg);\n'),
    # Pins: PinnedSliceState.pin / unpin in one critical section, in AOSP's order.
    ('pin listener not recorded', A, '            mListeners.put(token, pkg);\n', ''),
    ('specs not merged', A, '            mergeSpecsLocked(specs);\n        }\n\n        /** PinnedSliceState.unpin', '        }\n\n        /** PinnedSliceState.unpin'),
    ('null token refused before recording', A, '            mListeners.put(token, pkg);\n            try {',
     '            if (token == null) throw new NullPointerException();\n            mListeners.put(token, pkg);\n            try {'),
    ('null token: specs merged', A, '            mListeners.put(token, pkg);\n            try {',
     '            mListeners.put(token, pkg);\n            mergeSpecsLocked(specs);\n            try {'),
    ('pin: link and merge outside the recording section (split)', A,
     '        synchronized (mLock) {\n            PinnedSlice slice = mPinnedSlicesByUri.get(uri);\n            if (slice == null) {\n'
     '                slice = new PinnedSlice(uri, slicePkg);\n                mPinnedSlicesByUri.put(uri, slice);\n            }\n'
     '            slice.pinLocked(pkg, supported, token);\n        }\n',
     '        PinnedSlice slice;\n        synchronized (mLock) {\n            slice = mPinnedSlicesByUri.get(uri);\n            if (slice == null) {\n'
     '                slice = new PinnedSlice(uri, slicePkg);\n                mPinnedSlicesByUri.put(uri, slice);\n            }\n'
     '            slice.mListeners.put(token, pkg);\n        }\n        try {\n            token.linkToDeath(slice, 0);\n'
     '        } catch (RemoteException e) {\n        }\n        synchronized (mLock) {\n            slice.mergeSpecsLocked(supported);\n        }\n'),
    ('pin: link before the section, outside the lock', A,
     '        synchronized (mLock) {\n            PinnedSlice slice = mPinnedSlicesByUri.get(uri);\n            if (slice == null) {\n'
     '                slice = new PinnedSlice(uri, slicePkg);\n                mPinnedSlicesByUri.put(uri, slice);\n            }\n'
     '            slice.pinLocked(pkg, supported, token);\n        }\n',
     '        PinnedSlice slice;\n        synchronized (mLock) {\n            slice = mPinnedSlicesByUri.get(uri);\n            if (slice == null) {\n'
     '                slice = new PinnedSlice(uri, slicePkg);\n                mPinnedSlicesByUri.put(uri, slice);\n            }\n        }\n'
     '        try {\n            token.linkToDeath(slice, 0);\n        } catch (RemoteException e) {\n        }\n'
     '        synchronized (mLock) {\n            slice.mListeners.put(token, pkg);\n            slice.mergeSpecsLocked(supported);\n        }\n'),
    ('unpin without enforceAccess', A, 'enforceAccess(pkg, uri);\n        uri = ContentProvider.maybeAddUserId(uri, callingUserId());\n        boolean notPinned = false;',
     'uri = ContentProvider.maybeAddUserId(uri, callingUserId());\n        boolean notPinned = false;'),
    ('unpin removes the pin while a listener remains', A, '            } else if (slice.unpinLocked(token)) {', '            } else if (slice.unpinLocked(token) || true) {'),
    ('unpin keeps the state (and its recipient)', A, '                mPinnedSlicesByUri.remove(uri);\n            }\n        }\n        if (notPinned) {',
     '            }\n        }\n        if (notPinned) {'),
    ('unpin listener not removed', A, '            mListeners.remove(token);\n            return mListeners.isEmpty();', '            return mListeners.isEmpty();'),
    ('unpin does not unlink', A, '            token.unlinkToDeath(this, 0);\n', ''),
    ('unpin: access before verifyCaller', A,
     '        verifyCaller(pkg);\n        enforceAccess(pkg, uri);\n        uri = ContentProvider.maybeAddUserId(uri, callingUserId());\n        boolean notPinned = false;',
     '        enforceAccess(pkg, uri);\n        verifyCaller(pkg);\n        uri = ContentProvider.maybeAddUserId(uri, callingUserId());\n        boolean notPinned = false;'),
    ('unpin: not pinned before access', A,
     'enforceAccess(pkg, uri);\n        uri = ContentProvider.maybeAddUserId(uri, callingUserId());\n        boolean notPinned = false;',
     'Uri raw = uri;\n        uri = ContentProvider.maybeAddUserId(uri, callingUserId());\n        if (mPinnedSlicesByUri.get(uri) == null) return;\n'
     '        enforceAccess(pkg, raw);\n        boolean notPinned = false;'),
]

# Injected faults with a known verdict: the runner must score JVM errors (thrown, or swallowed by getAdapterBinder) and
# a missing launcher as ERROR, never as a kill; a behaviour change as KILLED; no change as SURVIVED.
RUNNER_SELFTEST = [
    ('NoClassDefFoundError thrown by a call', A, '        verifyCaller(pkg);\n        int callingUser = callingUserId();\n',
     '        verifyCaller(pkg);\n        if (pkg.equals("apps.r.compass")) throw new NoClassDefFoundError("injected");\n'
     '        int callingUser = callingUserId();\n', None, 'ERROR'),
    ('ExceptionInInitializerError swallowed while routing', A, '    private SliceManagerAdapter() {\n',
     '    private SliceManagerAdapter() {\n        if (true) throw new ExceptionInInitializerError("injected");\n', None, 'ERROR'),
    ('VerifyError thrown by a pin', A, '        String slicePkg = getProviderPkg(uri, user);\n',
     '        String slicePkg = getProviderPkg(uri, user);\n        if (slicePkg != null) throw new VerifyError("injected");\n', None, 'ERROR'),
    ('LinkageError swallowed by getAdapterBinder', A, '    public static SliceManagerAdapter getInstance() {\n',
     '    public static SliceManagerAdapter getInstance() {\n        if (Instance.SERVICE != null) throw new LinkageError("injected");\n',
     None, 'ERROR'),
    ('missing Java launcher', A, 'return ret.toArray(new Uri[ret.size()]);', 'return ret.toArray(new Uri[ret.size()]);',
     Path('/nonexistent/java'), 'ERROR'),
    ('a worker thread fails', A, '        verifyCaller(pkg);\n        int callingUser = callingUserId();\n',
     '        verifyCaller(pkg);\n        if (Thread.currentThread().isDaemon()) throw new IllegalStateException("injected worker failure");\n'
     '        int callingUser = callingUserId();\n', None, 'KILLED'),
    ('an uncaught exception on stderr', A, '        verifyCaller(pkg);\n        int callingUser = callingUserId();\n',
     '        verifyCaller(pkg);\n        if (System.getProperty("slice.injected") == null) {\n'
     '            System.setProperty("slice.injected", "1");\n            Thread.setDefaultUncaughtExceptionHandler(null);\n'
     '            Thread t = new Thread(() -> { throw new IllegalStateException("injected uncaught"); });\n            t.start();\n'
     '            try { t.join(); } catch (InterruptedException e) { }\n        }\n'
     '        int callingUser = callingUserId();\n', None, 'ERROR'),
    ('a JVM error in a worker, with a failed check', A, '        verifyCaller(pkg);\n        int callingUser = callingUserId();\n',
     '        verifyCaller(pkg);\n        if (Thread.currentThread().isDaemon()) {\n            System.setProperty("slice.jvm", "1");\n'
     '            throw new LinkageError("injected worker linkage error");\n        }\n'
     '        if (System.getProperty("slice.jvm") != null) return new Uri[] {Uri.parse("content://x/y")};\n'
     '        int callingUser = callingUserId();\n', None, 'ERROR'),
    ('a behaviour change', A, 'return ret.toArray(new Uri[ret.size()]);', 'return null;', None, 'KILLED'),
    ('no change', A, 'return ret.toArray(new Uri[ret.size()]);', 'return ret.toArray(new Uri[ret.size()]);', None, 'SURVIVED'),
]


def write(root, qualified_name, declaration):
    path = root / (qualified_name.replace('.', '/') + '.java')
    path.parent.mkdir(parents=True, exist_ok=True)
    package, _, _ = qualified_name.rpartition('.')
    path.write_text((f'package {package};\n' if package else '') + 'public ' + declaration)


def aosp_root():
    for p in (os.environ.get('AOSP_ROOT'), str(Path.home() / 'aosp'),
              str(Path.home() / 'aosp'), '~/aosp',
              '~/aosp'):
        if p and (Path(p) / AIDL).is_file():
            return Path(p)
    return None


def find_jdk(aosp):
    java_home = os.environ.get('JAVA_HOME')
    archs = ('darwin-arm64', 'darwin-x86') if platform.system() == 'Darwin' else ('linux-x86',)
    candidates = [Path(java_home) / 'bin'] if java_home else []
    candidates += [aosp / 'prebuilts/jdk/jdk21' / arch / 'bin' for arch in archs]
    javac = shutil.which('javac')
    if javac:
        candidates.append(Path(javac).parent)
    for candidate in candidates:
        try:
            if all(subprocess.run([candidate / tool, '-version'], capture_output=True).returncode == 0
                   for tool in ('javac', 'java')):
                return candidate
        except OSError:
            continue
    return None


def aidl_to_java(text, name, package):
    """The Java interface AOSP's aidl tool generates, reduced to its method set (each throws RemoteException)."""
    text = re.sub(r'/\*.*?\*/|//[^\n]*', '', text, flags=re.S)
    imports = re.findall(r'^import [^;]+;', text, re.M) + ['import android.os.IBinder;']
    body = text[text.index('{', text.index('interface ' + name)) + 1:text.rindex('}')]
    body = re.sub(r'@\w+(?:\((?:"[^"]*"|[^()"])*\))?\s*', '', body)
    body = re.sub(r'\boneway\s+', '', body)
    body = re.sub(r'\b(?:in|out|inout)\s+', '', body)
    methods = [' '.join(m.split()) for m in body.split(';') if m.strip()]
    decls = ''.join(f'    {m} throws android.os.RemoteException;\n' for m in methods)
    java = (f'package {package};\n' + '\n'.join(imports) + f'\npublic interface {name} extends android.os.IInterface {{\n'
            f'    public static abstract class Stub extends android.os.Binder implements {name} {{\n'
            '        public android.os.IBinder asBinder() { return this; }\n'
            # Stub.asInterface: null for null, the local object itself (queryLocalInterface) in process.
            f'        public static {name} asInterface(android.os.IBinder obj) {{\n'
            '            if (obj == null) return null;\n'
            f'            if (obj instanceof {name}) return ({name}) obj;\n'
            '            throw new AssertionError("a remote binder: " + obj);\n        }\n    }\n' + decls + '}\n')
    return java, [re.search(r'(\w+)\s*\(', m).group(1) for m in methods]


ROUTE_PARTS = ['    private static IBinder lookupAdapter(String name) {\n',
               '    private static IBinder getAdapterBinder(String fqcn) {\n']
ROUTE_SLICE_HEAD = '''package adapter.core;

import android.os.IBinder;

/** OHServiceManager's route methods: lookupAdapter and getAdapterBinder below are cut from OHServiceManager.java. */
public final class OHServiceManagerSlice {
    private static final String TAG = "OHServiceManager";

    /** OHServiceManager.getService / checkService answer lookupAdapter(name). */
    public static IBinder lookup(String name) {
        return lookupAdapter(name);
    }

'''


def cut(text, starts, where):
    """Each start line to its closing brace at class indentation; returns (failures, parts)."""
    fails, parts = [], []
    for start in starts:
        n = text.count(start)
        if n != 1:
            fails.append(f'FAIL {where}: {start.strip()[:70]!r} found {n} times')
            continue
        i = text.index(start)
        parts.append(text[i:text.index('\n    }\n', i) + 7])
    return fails, parts


def route_slice(route):
    fails, parts = cut(route, ROUTE_PARTS, 'OHServiceManager.java')
    return fails, ROUTE_SLICE_HEAD + '\n'.join(parts) + '}\n'


def java_code(text):
    """Java source with comments removed; string and char literals kept whole (a lexer, not a regex)."""
    out, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if text.startswith('//', i):
            i = text.find('\n', i)
            i = n if i < 0 else i
        elif text.startswith('/*', i):
            j = text.find('*/', i + 2)
            i = n if j < 0 else j + 2
            out.append(' ')
        elif c in '"\'':
            j = i + 1
            while j < n and text[j] != c:
                j += 2 if text[j] == '\\' else 1
            out.append(text[i:j + 1])
            i = j + 1
        else:
            out.append(c)
            i += 1
    return ''.join(out)


def aosp_slices(aosp, constants):
    """The AOSP sources compiled as cut; returns (failures, {path: source})."""
    fails, out = [], {}
    client = (aosp / CLIENT).read_text()
    if CLIENT_FIELDS not in client:
        fails.append('FAIL SliceManager.java: fields changed')
    f, parts = cut(client, CLIENT_PARTS, 'SliceManager.java')
    fails += f
    text = re.sub(r'@(?:NonNull|Nullable|PermissionResult|WorkerThread)\s+', '', '\n'.join(parts))
    out['android/app/slice/SliceManager.java'] = (CLIENT_HEAD + '    private static final String TAG = "SliceManager";\n\n'
                                                  + CLIENT_FIELDS + '\n' + text + '}\n')
    for path, head, starts, target in (
            (CONTENT_PROVIDER, PROVIDER_HEAD, PROVIDER_PARTS, 'android/content/ContentProvider.java'),
            (PARSING, PARSING_HEAD % constants, PARSING_PARTS, 'android/content/pm/parsing/FrameworkParsingPackageUtils.java'),
            (FILE_UTILS, FILE_UTILS_HEAD, FILE_UTILS_PARTS, 'android/os/FileUtils.java'),
            (SERVICE_MANAGER, SERVICE_MANAGER_HEAD, SERVICE_MANAGER_PARTS, 'android/os/ServiceManager.java')):
        f, parts = cut((aosp / path).read_text(), starts, path.rsplit('/', 1)[1])
        fails += f
        out[target] = head + '\n'.join(parts) + '}\n'
    out['android/net/Uri.java'] = (aosp / URI).read_text()
    out['android/net/UriCodec.java'] = (aosp / URI_CODEC).read_text()
    out['android/app/slice/SliceSpec.java'] = (aosp / SPEC).read_text()
    return fails, out


def check_aosp(aosp):
    """Pins, constants, protection levels and the route; returns (failures, constants)."""
    fails = []
    for path, text in AOSP_PINS:
        if text not in (aosp / path).read_text(errors='replace'):
            fails.append(f'FAIL pin {path}: {text.strip()[:70]!r}')
    constants = {}
    for name, (path, pattern) in CONSTANTS.items():
        m = re.search(pattern, (aosp / path).read_text())
        if not m:
            fails.append(f'FAIL constant {name} in {path}')
            continue
        constants[name] = m.group(1)
    manifest = (aosp / MANIFEST).read_text()
    for perm, level in PROTECTION.items():
        m = re.search(r'android:name="android\.permission\.%s"[^>]*?android:protectionLevel="([^"]*)"' % perm, manifest, re.S)
        if not m or m.group(1) != level:
            fails.append(f'FAIL protection level of {perm}: {m.group(1) if m else None} (expected {level})')
    # The live code (comments removed): case "slice" returns the adapter.  The harness also runs the route.
    if len(re.findall(r'case "slice":\s*return getAdapterBinder\("adapter\.slice\.SliceManagerAdapter"\);',
                      java_code(ROUTE.read_text()))) != 1:
        fails.append('FAIL slice Binder route missing in the code of OHServiceManager.lookupAdapter')
    return fails, constants


SUMMARY = re.compile(r'^passed=(\d+) failed=(\d+)( .*)?$', re.M)


def run(jdk, generated, sources, java=None):
    """Compile and run.  Returns (status, output): 'pass' (rc 0, one summary, failed=0, nothing after it), 'fail' (rc 1,
    one summary, failed>0, reason CHECK or UNEXPECTED: a check failed), 'compile' (javac did not build it), 'error'
    (anything else, including the harness's own ERROR summary for a JVM error)."""
    route_fails, route_src = route_slice(sources[ROUTE])
    if route_fails:
        return 'error', '\n'.join(route_fails)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name, declaration in generated['fixtures'].items():
            write(root, name, declaration)
        files = dict(generated['aosp'])
        files.update({'android/app/slice/ISliceManager.java': generated['aidl'],
                      'adapter/slice/SliceManagerAdapter.java': sources[ADAPTER],
                      'adapter/core/OHServiceManagerSlice.java': route_src,
                 # This binary exercises its own service with the unrelated GMS route closed.
                 'adapter/core/GmsM403Flags.java': 'package adapter.core; '
                                                  'final class GmsM403Flags { static boolean content() { return false; } }',
                      'adapter/packagemanager/PermissionMapper.java': sources[PERMISSION_MAPPER],
                      'Main.java': HARNESS})
        for name, text in files.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        out = root / 'classes'
        try:
            compiled = subprocess.run([str(jdk / 'javac'), '-nowarn', '-d', str(out)]
                                      + [str(p) for p in root.rglob('*.java')], capture_output=True, text=True)
        except OSError as e:
            return 'compile', str(e)
        if compiled.returncode or not (out / 'Main.class').exists():
            return 'compile', compiled.stdout + compiled.stderr
        try:
            result = subprocess.run([str(java or jdk / 'java'), '-cp', str(out), 'Main'], capture_output=True, text=True,
                                    timeout=300)
        except (OSError, subprocess.TimeoutExpired) as e:
            return 'error', str(e)
        text = result.stdout + result.stderr
        if 'Exception in thread' in text:
            # A thread died with an uncaught exception the harness did not capture: never a pass or a kill.
            return 'error', f'rc={result.returncode} uncaught exception in a thread: ' + text
        summary = SUMMARY.findall(result.stdout)
        if len(summary) == 1:
            _, failed, reason = summary[0]
            reason = reason.strip()
            if result.returncode == 0 and failed == '0' and not reason:
                return 'pass', text
            if result.returncode == 1 and int(failed) > 0 and reason.startswith(('CHECK ', 'UNEXPECTED ')):
                return 'fail', text
        return 'error', f'rc={result.returncode} ' + text


def main():
    aosp = aosp_root()
    if aosp is None:
        print(f'FAIL set AOSP_ROOT to the AOSP 17 tree containing {AIDL}')
        return 1
    fails, constants = check_aosp(aosp)
    aidl, methods = aidl_to_java((aosp / AIDL).read_text(), 'ISliceManager', 'android.app.slice')
    slice_fails, aosp_src = aosp_slices(aosp, constants)
    fails += slice_fails
    if len(methods) != len(set(methods)) or len(methods) < 11:
        fails.append(f'FAIL AIDL method set not parsed: {methods}')
    if fails:
        print('\n'.join(fails))
        return 1
    print(f'pins: {len(AOSP_PINS)} AOSP texts, {len(constants)} constants, {len(PROTECTION)} protection levels, '
          f'route, ISliceManager methods: {len(methods)}, client parts: {len(CLIENT_PARTS)}, '
          f'AOSP helper parts: {len(PROVIDER_PARTS) + len(PARSING_PARTS) + len(FILE_UTILS_PARTS) + len(SERVICE_MANAGER_PARTS)}, '
          f'route parts: {len(ROUTE_PARTS)}')
    jdk = find_jdk(aosp)
    if jdk is None:
        print('FAIL no working JDK (java and javac); set JAVA_HOME to a JDK directory')
        return 1
    generated = {'fixtures': fixtures(constants), 'aidl': aidl, 'aosp': aosp_src}
    sources = {ADAPTER: ADAPTER.read_text(), ROUTE: ROUTE.read_text(), PERMISSION_MAPPER: PERMISSION_MAPPER.read_text()}
    status, output = run(jdk, generated, sources)
    print(output, end='')
    if status != 'pass':
        print(f'FAIL run: {status}')
        return 1
    if '--selftest-mutations' in sys.argv:
        java = Path('/nonexistent/java') if '--inject-tool-failure' in sys.argv else None
        counts = {'KILLED': 0, 'NOCOMPILE': 0, 'SURVIVED': 0, 'ERROR': 0}

        def one(mutation):
            name, target, old, new = mutation
            n = sources[target].count(old)
            if n != 1:
                return name, 'ERROR', f'anchor found {n} times'
            mutated = dict(sources)
            mutated[target] = sources[target].replace(old, new)
            status, output = run(jdk, generated, mutated, java)
            verdict = {'fail': 'KILLED', 'compile': 'NOCOMPILE', 'pass': 'SURVIVED'}.get(status, 'ERROR')
            reason = next((l for l in output.splitlines() if l.startswith(('passed=', 'rc=')) or 'error:' in l), '')
            return name, verdict, reason

        with ThreadPoolExecutor(max_workers=4) as pool:
            for name, verdict, reason in pool.map(one, MUTATIONS):
                counts[verdict] += 1
                print(f'MUTATION {verdict} {name}' + (f'  [{reason[:140]}]' if verdict != 'SURVIVED' else ''))
        print('mutations: ' + ', '.join(f'{k}={n}' for k, n in counts.items()) + f' of {len(MUTATIONS)}')

        def injected(case):
            name, target, old, new, launcher, expected = case
            if sources[target].count(old) != 1:
                return name, expected, 'BADPAT', ''
            mutated = dict(sources)
            mutated[target] = sources[target].replace(old, new)
            status, output = run(jdk, generated, mutated, launcher)
            verdict = {'fail': 'KILLED', 'compile': 'NOCOMPILE', 'pass': 'SURVIVED'}.get(status, 'ERROR')
            reason = next((l for l in output.splitlines() if l.startswith(('passed=', 'rc='))), '')
            return name, expected, verdict, reason

        with ThreadPoolExecutor(max_workers=4) as pool:
            selftest = list(pool.map(injected, RUNNER_SELFTEST))
        good = 0
        for name, expected, verdict, reason in selftest:
            good += verdict == expected
            print(f'RUNNER {"OK" if verdict == expected else "WRONG"} {name}: {verdict} (expected {expected})  [{reason[:120]}]')
        print(f'runner self-check: {good}/{len(RUNNER_SELFTEST)} as expected')
        if counts['KILLED'] != len(MUTATIONS) or good != len(RUNNER_SELFTEST):
            return 1
    print('host_slice_test: PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())
