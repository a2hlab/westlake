#!/usr/bin/env python3
# host-suite: darwin-safe
"""Round r4s regression & mutation suite for:
  - Boundary D1/D2: Pinned GMS Chimera delegating Binder scope
    (Binder.matchesD2DelegatedLocalCall + D2OperationPermission + D2PeerIdentity)
    and AccountManagerAdapter.discover() foreign-service-caller identity clearing.
  - Boundary E: Official pinned Play Store (com.android.vending) platform
    forceQueryable visibility in GmsModernMetadata.readPinnedForeign().
"""
import argparse
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq

ROOT = Path(__file__).resolve().parents[2]
BINDER_PATCH = 'src/aosp_patches/frameworks/base/core/java/android/os/Binder.java.patch'
OP = 'src/framework/app-bridge/activity/java/D2OperationPermission.java'
PEER = 'src/framework/app-bridge/activity/java/D2PeerIdentity.java'
CHANNEL = 'src/framework/app-bridge/activity/java/D2Channel.java'
SESSION = 'src/framework/app-bridge/activity/java/D2BinderSession.java'
ACCOUNT = 'src/framework/app-bridge/account/java/AccountManagerAdapter.java'
MODERN = 'src/framework/app-bridge/package-manager/java/GmsModernMetadata.java'
TRUST = 'src/framework/app-bridge/package-manager/java/GmsPackageTrust.java'
QUERIES = 'src/framework/app-bridge/package-manager/java/GmsPackageQueries.java'
VIS = 'src/framework/app-bridge/package-manager/java/GmsPackageVisibility.java'
BMS_ID = 'src/framework/app-bridge/package-manager/java/BmsInstallationIdentity.java'
BMS_REC = 'src/framework/app-bridge/package-manager/java/BmsMinimalPackageRecord.java'

GMS_PIN = '5f2391277b1dbd489000467e4c2fa6af802430080457dce2f618992e9dfb5402'
VENDING_PIN = '7ce83c1b71f3d572fed04c8d40c5cb10ff75e6d87d9df6fbd53f0468c2905053'


def extract_binder_d2_block(patch_text):
    added = []
    in_first = False
    for line in patch_text.splitlines():
        if line.startswith('@@ -1216,'):
            in_first = True
            continue
        if in_first and line.startswith('@@'):
            break
        if in_first and line.startswith('+') and not line.startswith('+++'):
            added.append(line[1:])
    assert added, 'failed to extract D2LocalCall block from Binder.java.patch'
    return '\n'.join(added)


def extract_method(src, signature_regex):
    m = re.search(signature_regex, src)
    assert m, f'missing method matching {signature_regex}'
    start = m.start()
    brace = src.index('{', m.end())
    depth = 0
    for i in range(brace, len(src)):
        c = src[i]
        if c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0:
                return src[start:i + 1]
    raise AssertionError(f'unterminated method for {signature_regex}')


STUBS = {
    'android/os/Process.java': '''package android.os;
public final class Process {
    public static int myUid = 20010202;
    public static int myPid = 5279;
    public static final int INVALID_UID = -1;
    public static int myUid() { return myUid; }
    public static int myPid() { return myPid; }
}''',
    'android/os/UserHandle.java': '''package android.os;
public final class UserHandle {
    public static int getUserId(int uid) { return uid / 200000; }
}''',
    'android/os/RemoteException.java': '''package android.os;
public class RemoteException extends Exception {}''',
    'android/os/IBinder.java': '''package android.os;
public interface IBinder {
    int FLAG_ONEWAY = 1;
    boolean transact(int code, Parcel data, Parcel reply, int flags) throws RemoteException;
}''',
    'android/os/Parcel.java': '''package android.os;
public final class Parcel {
    public static Parcel obtain() { return new Parcel(); }
    public void setDataPosition(int p) {}
    public void setDataSize(int s) {}
    public void writeException(Exception e) {}
    public void recycle() {}
}''',
    'android/content/IContentProvider.java': '''package android.content;
public interface IContentProvider {}''',
    'android/content/ComponentName.java': '''package android.content;
public final class ComponentName {
    private final String pkg, cls;
    public ComponentName(String pkg, String cls) { this.pkg = pkg; this.cls = cls; }
    public String getPackageName() { return pkg; }
    public String getClassName() { return cls; }
}''',
    'org/json/JSONException.java': 'package org.json; public class JSONException extends Exception { public JSONException(String m) { super(m); } }',
    'org/json/JSONTokener.java': '''package org.json;
public class JSONTokener {
    private final String raw;
    public JSONTokener(String s) { this.raw = s; }
    public Object nextValue() throws JSONException { return new JSONObject(raw); }
    public boolean more() { return false; }
}''',
    'org/json/JSONObject.java': '''package org.json;
public class JSONObject {
    public JSONObject() {}
    public JSONObject(String s) throws JSONException { if (s == null || s.isEmpty()) throw new JSONException("empty"); }
    public JSONObject put(String k, Object v) throws JSONException { return this; }
    public JSONObject put(String k, int v) throws JSONException { return this; }
    public JSONObject put(String k, long v) throws JSONException { return this; }
    public JSONObject put(String k, boolean v) throws JSONException { return this; }
    public JSONObject getJSONObject(String k) { return this; }
    public Object get(String k) { return Boolean.TRUE; }
    public Object opt(String k) { return null; }
    public boolean has(String k) { return false; }
    public long getLong(String k) { return 1L; }
    public java.util.Iterator<String> keys() { return java.util.Collections.emptyIterator(); }
    @Override public String toString() { return "{}"; }
}''',
    'android/content/IntentFilter.java': '''package android.content;
import android.net.Uri;
import java.util.Set;
public class IntentFilter {
    public int match(String a, String t, String s, Uri d, Set<String> c, String tag, boolean b, Set<String> p) { return -1; }
}''',
    'com/android/internal/pm/pkg/component/ParsedIntentInfo.java': '''package com.android.internal.pm.pkg.component;
import android.content.IntentFilter;
public interface ParsedIntentInfo { IntentFilter getIntentFilter(); }''',
    'com/android/internal/pm/pkg/component/ParsedMainComponent.java': '''package com.android.internal.pm.pkg.component;
import java.util.*;
public interface ParsedMainComponent {
    boolean isExported();
    List<ParsedIntentInfo> getIntents();
}''',
    'com/android/internal/pm/pkg/component/ParsedProvider.java': '''package com.android.internal.pm.pkg.component;
public interface ParsedProvider extends ParsedMainComponent {
    String getAuthority();
}''',
    'android/content/Intent.java': '''package android.content;
import java.util.*;
public class Intent {
    public final String action;
    public String pkg;
    public Intent(String action) { this.action = action; }
    public Intent setPackage(String pkg) { this.pkg = pkg; return this; }
    public String getAction() { return action; }
    public Set<String> getCategories() { return null; }
    public String getScheme() { return null; }
    public String getType() { return null; }
    public android.net.Uri getData() { return null; }
}''',
    'android/net/Uri.java': '''package android.net;
public class Uri { public String getHost() { return null; } public int getPort() { return -1; } }''',
    'android/content/Context.java': '''package android.content;
import android.content.pm.PackageManager;
import android.content.res.Resources;
public class Context {
    public String pkg = "com.google.android.gms";
    public PackageManager pm;
    public Object permissionService;
    public String getPackageName() { return pkg; }
    public PackageManager getPackageManager() { return pm; }
    public Resources getResources() { return new Resources(); }
    @SuppressWarnings("unchecked")
    public <T> T getSystemService(Class<T> cls) { return (T) permissionService; }
}''',
    'android/content/res/Resources.java': '''package android.content.res;
import android.util.DisplayMetrics;
public class Resources {
    public DisplayMetrics getDisplayMetrics() { return new DisplayMetrics(); }
    public String getConfiguration() { return "cfg0"; }
}''',
    'android/util/DisplayMetrics.java': '''package android.util;
public class DisplayMetrics {}''',
    'android/app/ActivityThread.java': '''package android.app;
import android.content.Context;
public final class ActivityThread {
    public static String currentPkg = "com.google.android.gms";
    public static Context appContext;
    public static final ActivityThread INSTANCE = new ActivityThread();
    public static String currentPackageName() { return currentPkg; }
    public static Context currentApplication() { return appContext; }
    public static ActivityThread currentActivityThread() { return INSTANCE; }
    public Context getSystemContext() { return appContext; }
}''',
    'android/app/AppOpsManager.java': '''package android.app;
public final class AppOpsManager {
    public static final int OP_NONE = -1;
    public static int permissionToOpCode(String p) { return OP_NONE; }
}''',
    'android/permission/PermissionManager.java': '''package android.permission;
import java.util.*;
import java.util.function.ToIntFunction;
public class PermissionManager {
    public static boolean trackLocal = true;
    public static ToIntFunction<String> lastCheck;
    public static void setD2ThreadPermissionCheck(ToIntFunction<String> check) { lastCheck = check; }
    public static boolean tracksD2LocalCalls() { return trackLocal; }
    public List<?> getSplitPermissions(boolean b) { return Collections.emptyList(); }
}''',
    'android/content/pm/Signature.java': '''package android.content.pm;
public class Signature {
    private final byte[] bytes;
    public Signature(byte[] bytes) { this.bytes = bytes; }
    public byte[] toByteArray() { return bytes; }
}''',
    'android/content/pm/SigningDetails.java': '''package android.content.pm;
public class SigningDetails {
    public interface CertCapabilities { int PERMISSION = 1; }
    public final Signature[] signatures;
    public SigningDetails(Signature... sigs) { this.signatures = sigs; }
    public boolean hasSignatures() { return signatures != null && signatures.length > 0; }
    public Signature[] getSignatures() { return signatures; }
    public boolean checkCapability(SigningDetails other, int cap) { return false; }
    public boolean hasCommonSignerWithCapability(SigningDetails other, int cap) { return false; }
    public boolean signaturesMatchExactly(SigningDetails other) { return false; }
}''',
    'android/content/pm/PermissionInfo.java': '''package android.content.pm;
public class PermissionInfo {
    public static final int PROTECTION_NORMAL = 0;
    public static final int PROTECTION_SIGNATURE = 2;
    public static final int PROTECTION_MASK_BASE = 15;
    public static final int PROTECTION_FLAG_INSTANT = 0x1000;
    public String name;
    public int protectionLevel;
}''',
    'android/content/pm/ApplicationInfo.java': '''package android.content.pm;
public class ApplicationInfo {
    public int uid;
    public String packageName;
}''',
    'android/content/pm/ServiceInfo.java': '''package android.content.pm;
import android.os.Bundle;
public class ServiceInfo {
    public String packageName;
    public String name;
    public String permission;
    public ApplicationInfo applicationInfo;
    public Bundle metaData;
}''',
    'android/content/pm/ResolveInfo.java': '''package android.content.pm;
public class ResolveInfo {
    public ServiceInfo serviceInfo;
}''',
    'android/content/pm/PackageManager.java': '''package android.content.pm;
import android.content.ComponentName;
import android.content.Intent;
import java.util.*;
public class PackageManager {
    public static final int GET_META_DATA = 128;
    public static final int MATCH_DIRECT_BOOT_AWARE = 0x00080000;
    public static final int MATCH_DIRECT_BOOT_UNAWARE = 0x00040000;
    public static final int MATCH_SYSTEM_ONLY = 0x00100000;
    public boolean hasSystemFeature(String f) { return false; }
    public List<ResolveInfo> queryIntentServices(Intent i, int flags) { return Collections.emptyList(); }
    public ServiceInfo getServiceInfo(ComponentName c, int flags) { return null; }
}''',
    'android/content/pm/PackageParser.java': '''package android.content.pm;
import java.util.*;
public class PackageParser {
    public static class Permission {
        public PermissionInfo info = new PermissionInfo();
        public boolean tree;
    }
    public static class Package {
        public String packageName;
        public SigningDetails mSigningDetails;
        public List<String> requestedPermissions = new ArrayList<>();
        public List<Permission> permissions = new ArrayList<>();
    }
}''',
    'android/os/Bundle.java': '''package android.os;
public class Bundle {}''',
    'android/accounts/AccountManager.java': '''package android.accounts;
public class AccountManager {
    public static final String ACTION_AUTHENTICATOR_INTENT = "android.accounts.AccountAuthenticator";
}''',
    'android/content/pm/parsing/result/ParseResult.java': '''package android.content.pm.parsing.result;
public interface ParseResult<T> {
    boolean isSuccess();
    T getResult();
    String getErrorMessage();
}''',
    'android/content/pm/parsing/result/ParseTypeImpl.java': '''package android.content.pm.parsing.result;
public class ParseTypeImpl {
    public static ParseTypeImpl forParsingWithoutPlatformCompat() { return new ParseTypeImpl(); }
}''',
    'com/android/internal/pm/parsing/pkg/ParsedPackage.java': '''package com.android.internal.pm.parsing.pkg;
import android.content.pm.SigningDetails;
import com.android.server.pm.pkg.AndroidPackage;
public interface ParsedPackage extends AndroidPackage {
    ParsedPackage setSigningDetails(SigningDetails sd);
    AndroidPackage hideAsFinal();
}''',
    'com/android/internal/pm/parsing/pkg/PackageImpl.java': '''package com.android.internal.pm.parsing.pkg;
import android.content.pm.SigningDetails;
import com.android.internal.pm.pkg.parsing.ParsingPackage;
import com.android.server.pm.pkg.AndroidPackage;
import java.util.*;
public class PackageImpl implements ParsingPackage, ParsedPackage {
    public String pkg;
    public long versionCode;
    public boolean forceQueryable;
    public SigningDetails signingDetails;
    public int targetSdk = 34;
    public Set<String> queriesPackages = new HashSet<>();
    public List<String> requestedPermissions = new ArrayList<>();
    public static PackageImpl forParsing(String name, String base, String code, Object attrs, boolean core, Object cb) {
        return new PackageImpl();
    }
    @Override public boolean isForceQueryable() { return forceQueryable; }
    @Override public ParsingPackage setForceQueryable(boolean v) { forceQueryable = v; return this; }
    @Override public ParsedPackage hideAsParsed() { return this; }
    @Override public String getPackageName() { return pkg; }
    @Override public long getLongVersionCode() { return versionCode; }
    @Override public ParsedPackage setSigningDetails(SigningDetails sd) { signingDetails = sd; return this; }
    @Override public SigningDetails getSigningDetails() { return signingDetails; }
    @Override public AndroidPackage hideAsFinal() { return this; }
    @Override public int getTargetSdkVersion() { return targetSdk; }
    @Override public Set<String> getQueriesPackages() { return queriesPackages; }
    @Override public List<String> getRequestedPermissions() { return requestedPermissions; }
    @Override public List<String> getProtectedBroadcasts() { return Collections.emptyList(); }
    @Override public List<String> getUsesLibraries() { return Collections.emptyList(); }
    @Override public List<String> getUsesOptionalLibraries() { return Collections.emptyList(); }
    @Override public List<String> getLibraryNames() { return Collections.emptyList(); }
}''',
    'com/android/internal/pm/pkg/parsing/ParsingPackage.java': '''package com.android.internal.pm.pkg.parsing;
import com.android.internal.pm.parsing.pkg.ParsedPackage;
public interface ParsingPackage {
    boolean isForceQueryable();
    ParsingPackage setForceQueryable(boolean v);
    ParsedPackage hideAsParsed();
}''',
    'com/android/internal/pm/pkg/parsing/ParsingPackageUtils.java': '''package com.android.internal.pm.pkg.parsing;
import android.content.pm.SigningDetails;
import android.content.pm.parsing.result.ParseResult;
import android.content.pm.parsing.result.ParseTypeImpl;
import android.content.res.TypedArray;
import com.android.internal.pm.parsing.pkg.PackageImpl;
import com.android.internal.pm.parsing.pkg.ParsedPackage;
import java.io.File;
import java.util.*;
public class ParsingPackageUtils {
    public static final Map<String, PackageImpl> FIXTURE_PKGS = new HashMap<>();
    public static final Map<String, SigningDetails> FIXTURE_SIGS = new HashMap<>();
    public interface Callback {
        boolean hasFeature(String feature);
        ParsingPackage startParsingPackage(String name, String basePath, String code, TypedArray attributes, boolean core);
        Set<String> getHiddenApiWhitelistedApps();
        Set<String> getInstallConstraintsAllowlist();
    }
    public ParsingPackageUtils(Object a, Object b, Object c, Callback cb) {}
    public ParseResult<ParsingPackage> parsePackage(ParseTypeImpl input, File target, int flags) {
        PackageImpl p = FIXTURE_PKGS.get(target.getAbsolutePath());
        if (p == null) return fail("missing fixture for " + target.getAbsolutePath());
        PackageImpl copy = new PackageImpl();
        copy.pkg = p.pkg; copy.versionCode = p.versionCode; copy.forceQueryable = p.forceQueryable;
        copy.targetSdk = p.targetSdk; copy.queriesPackages.addAll(p.queriesPackages);
        return ok(copy);
    }
    public static ParseResult<SigningDetails> getSigningDetails(ParseTypeImpl input, ParsedPackage pkg, boolean skipVerify) {
        SigningDetails sd = FIXTURE_SIGS.get(pkg.getPackageName());
        return sd == null ? fail("no sig") : ok(sd);
    }
    private static <T> ParseResult<T> ok(T val) {
        return new ParseResult<>() {
            public boolean isSuccess() { return true; }
            public T getResult() { return val; }
            public String getErrorMessage() { return null; }
        };
    }
    private static <T> ParseResult<T> fail(String msg) {
        return new ParseResult<>() {
            public boolean isSuccess() { return false; }
            public T getResult() { return null; }
            public String getErrorMessage() { return msg; }
        };
    }
}''',
    'android/content/res/TypedArray.java': '''package android.content.res;
public class TypedArray {}''',
    'com/android/server/pm/pkg/AndroidPackage.java': '''package com.android.server.pm.pkg;
import android.content.Intent;
import android.content.pm.SigningDetails;
import com.android.internal.pm.pkg.component.ParsedMainComponent;
import com.android.internal.pm.pkg.component.ParsedProvider;
import java.util.*;
public interface AndroidPackage {
    String getPackageName();
    long getLongVersionCode();
    boolean isForceQueryable();
    SigningDetails getSigningDetails();
    int getTargetSdkVersion();
    Set<String> getQueriesPackages();
    List<String> getRequestedPermissions();
    List<String> getProtectedBroadcasts();
    List<String> getUsesLibraries();
    List<String> getUsesOptionalLibraries();
    List<String> getLibraryNames();
    default List<ParsedMainComponent> getActivities() { return Collections.emptyList(); }
    default List<ParsedMainComponent> getServices() { return Collections.emptyList(); }
    default List<ParsedMainComponent> getReceivers() { return Collections.emptyList(); }
    default List<ParsedProvider> getProviders() { return Collections.emptyList(); }
    default Set<String> getQueriesProviders() { return Collections.emptySet(); }
    default List<Intent> getQueriesIntents() { return Collections.emptyList(); }
}''',
    'adapter/core/GmsD2Feature.java': '''package adapter.core;
public final class GmsD2Feature {
    public static boolean enabled = true;
    public static boolean enabled() { return enabled; }
}''',
    'adapter/core/GmsM403Flags.java': '''package adapter.core;
public final class GmsM403Flags {
    public static boolean content = false;
    public static boolean content() { return content; }
    public static boolean visibility() { return true; }
    public static boolean enabled() { return true; }
    public static boolean anyEnabled() { return true; }
}''',
    'adapter/core/AdapterLog.java': '''package adapter.core;
public final class AdapterLog {
    public static void w(String tag, String msg) {}
}''',
    'adapter/core/GmsM403Runtime.java': '''package adapter.core;
import adapter.packagemanager.BmsInstallationIdentity;
public final class GmsM403Runtime {
    public static BmsInstallationIdentity principal;
    public static BmsInstallationIdentity principal() { return principal; }
    public static BmsInstallationIdentity principal(boolean m403) { return principal; }
    public static String preparedPackageName() { return principal == null ? null : principal.packageName; }
}''',
    'adapter/webview/PreinstalledApkInfoBuilder.java': '''package adapter.webview;
public final class PreinstalledApkInfoBuilder {
    public static String apkPathFor(String name) { return null; }
}''',
    'adapter/packagemanager/PermissionMapper.java': '''package adapter.packagemanager;
import java.util.*;
public final class PermissionMapper {
    public static List<String> mapToOHAll(String p) { return Collections.emptyList(); }
    public static boolean isPseudo(String p) { return false; }
}''',
    'adapter/packagemanager/GmsBmsCatalogue.java': '''package adapter.packagemanager;
import java.util.*;
public final class GmsBmsCatalogue {
    public static final class Entry {
        public final BmsInstallationIdentity identity;
        public final boolean enabled;
        public final long versionCode;
        public final String fingerprint;
        public Entry(BmsInstallationIdentity id, boolean enabled, long ver, String sig) {
            this.identity = id; this.enabled = enabled; this.versionCode = ver; this.fingerprint = sig;
        }
    }
    public static Map<String, Entry> entries = new HashMap<>();
    public static GmsBmsCatalogue current(boolean m403) { return new GmsBmsCatalogue(); }
    public Collection<Entry> all() { return entries.values(); }
    public Entry get(String name) { return entries.get(name); }
}''',
    'adapter/packagemanager/PackageManagerAdapter.java': '''package adapter.packagemanager;
import java.util.*;
public final class PackageManagerAdapter {
    public record D2Installation(String bundle, int uid, int user, int token, String codePath,
            String fingerprint, long installTime, long updateTime, long version, List<String> members) {}
    public record D2PermissionPackage(String bundle, int uid, String codePath, String fingerprint,
            long installTime, long updateTime, long version) {
        public boolean matches(D2Installation i) { return bundle.equals(i.bundle()) && uid == i.uid(); }
    }
    public static final class PackageReadRoute {
        public static final int CALLER_USER = -1;
        public final boolean visibility, m403, d2;
        public final int targetUser;
        public PackageReadRoute(boolean v, boolean m, boolean d, int u) {
            visibility = v; m403 = m; d2 = d; targetUser = u;
        }
        public boolean visibility() { return visibility; }
        public boolean m403() { return m403; }
        public boolean d2() { return d2; }
        public boolean admitted() { return m403 || d2; }
        public boolean hasTargetUser() { return targetUser >= 0; }
        public int targetUser() { return targetUser; }
    }
    static BmsMinimalPackageRecord readAdmittedPackageMinimalRecord(String n, PackageReadRoute r) {
        return BmsMinimalPackageRecord.failed(BmsMinimalPackageRecord.Status.DISABLED);
    }
    public static final Map<String, D2Installation> installations = new HashMap<>();
    public static final Map<String, D2Installation> discovered = new HashMap<>();
    public static final Map<String, BmsInstallationIdentity> identities = new HashMap<>();
    public static final Map<String, String> committedJson = new HashMap<>();
    public static D2Installation d2Installation(int uid, String pkg) {
        D2Installation inst = installations.get(pkg);
        return inst != null && (uid < 0 || inst.uid() == uid) ? inst : null;
    }
    public static D2Installation d2DiscoverInstallation(String pkg) { return discovered.get(pkg); }
    public static BmsInstallationIdentity d2InstalledIdentity(String pkg) {
        BmsInstallationIdentity id = identities.get(pkg);
        if (id == null) throw new IllegalStateException("no identity for " + pkg);
        return id;
    }
    public static String gmsCommittedBundleInfo(String pkg) { return committedJson.get(pkg); }
    public static List<D2PermissionPackage> d2PermissionPackages() { return Collections.emptyList(); }
}''',
    'adapter/packagemanager/AndroidPackageResolver.java': '''package adapter.packagemanager;
import android.content.pm.PackageParser;
import android.content.pm.SigningDetails;
import java.util.*;
public final class AndroidPackageResolver {
    public static final String PLATFORM_PACKAGE = "android";
    public static final Map<String, PackageParser.Package> manifests = new HashMap<>();
    public static PackageParser.Package d2ReadInstalledManifest(PackageManagerAdapter.D2Installation inst) {
        return manifests.get(inst.bundle() + ":" + inst.codePath());
    }
    public static PackageParser.Package d2ReadPermissionManifest(PackageManagerAdapter.D2PermissionPackage p, boolean b) {
        return null;
    }
    public static SigningDetails d2VerifiedSigningDetails(PackageParser.Package pkg) {
        return pkg == null ? null : pkg.mSigningDetails;
    }
    public static Map<String, Integer> frameworkPermissionLevels() { return Collections.emptyMap(); }
    public static boolean isSystemPartition(String p) { return false; }
    public static boolean canResolve(String name, PackageManagerAdapter.PackageReadRoute r) { return false; }
    public static boolean verifiedPreinstalledApk(String name) { return false; }
    public static void invalidate(String name) {}
}''',
    'adapter/activity/D2ServiceRouter.java': '''package adapter.activity;
public final class D2ServiceRouter {
    public static final class Peer {
        public final int uid, pid;
        public Peer(int uid, int pid) { this.uid = uid; this.pid = pid; }
    }
    public static final class App {
        public final String packageName;
        public final int uid;
        public App(String p, int u) { packageName = p; uid = u; }
    }
    public static final class Target {
        public final App owner;
        public final String permission;
        public Target(App o, String perm) { owner = o; permission = perm; }
    }
}''',
    'adapter/activity/D2UnixSocket.java': '''package adapter.activity;
import java.io.IOException;
public final class D2UnixSocket {
    public boolean peerProcessAlive() throws IOException { return true; }
    public static boolean pidFdMatchesLiveProcess(int fd, int pid) { return true; }
}''',
    'adapter/activity/D2Frame.java': '''package adapter.activity;
public final class D2Frame {
    public record Origin(String name, int uid, int pid, int token, long installed, long updated, long version) {}
    public Origin origin;
    public int originPidFd() { return -1; }
}''',
    'adapter/activity/D2Channel.java': '''package adapter.activity;
import java.io.IOException;
import java.util.concurrent.Callable;
final class D2Channel {
    final class Receipt {
        final Object target;
        final Object localParent;
        Receipt(Object target) throws IOException {
            this.target = target;
            this.localParent = D2OperationPermission.localBinderParent();
        }
        boolean isCurrent(D2Channel c) { return c == D2Channel.this; }
        boolean matchesTarget() { return D2OperationPermission.matchesLocalBinder(target, localParent); }
    }
    <T> T checkAuthority(Callable<T> c) throws IOException {
        try { return c.call(); } catch (IOException e) { throw e; } catch (Exception e) { throw new IOException(e); }
    }
}''',
    'com/example/samecl/SameClBinder.java': '''package com.example.samecl;
import android.os.Binder;
import android.os.Parcel;
public class SameClBinder extends Binder {
    private final Runnable check;
    public SameClBinder(Runnable check) { this.check = check; }
    @Override protected boolean onTransact(int code, Parcel data, Parcel reply, int flags) {
        if (check != null) check.run();
        return true;
    }
}''',
    'adapter/activity/D2BinderSession.java': '''package adapter.activity;
import java.io.IOException;
final class D2BinderSession {
    static D2OperationPermission.Scope install(D2OperationPermission.Scope s) {
        return D2OperationPermission.install(s);
    }
    static D2Channel.Receipt makeReceipt(D2Channel ch, Object target) throws IOException {
        return ch.new Receipt(target);
    }
}''',
}

BINDER_TEMPLATE = '''package android.os;
public class Binder implements IBinder {
    public static int callingUid = Process.myUid;
    public static int callingPid = Process.myPid;
    public static int getCallingUid() { return callingUid; }
    public static int getCallingPid() { return callingPid; }
    public static long clearCallingIdentity() {
        long prev = (((long) callingUid) << 32) | (callingPid & 0xffffffffL);
        callingUid = Process.myUid();
        callingPid = Process.myPid();
        return prev;
    }
    public static void restoreCallingIdentity(long token) {
        callingUid = (int) (token >>> 32);
        callingPid = (int) token;
    }
    // PRODUCTION_D2_LOCAL_CALL
    @Override
    public final boolean transact(int code, Parcel data, Parcel reply, int flags) throws RemoteException {
        if (android.permission.PermissionManager.tracksD2LocalCalls()) {
            final D2LocalCall parent = sD2LocalCall.get();
            sD2LocalCall.set(new D2LocalCall(this, parent));
            try {
                return onTransact(code, data, reply, flags);
            } finally {
                if (parent == null) sD2LocalCall.remove();
                else sD2LocalCall.set(parent);
            }
        }
        return onTransact(code, data, reply, flags);
    }
    public static void runUnderKernelExecSentinel(Runnable body) {
        final D2LocalCall enclosing = sD2LocalCall.get();
        if (enclosing != null) sD2LocalCall.set(new D2LocalCall(null, enclosing));
        try {
            body.run();
        } finally {
            if (enclosing != null) sD2LocalCall.set(enclosing);
        }
    }
    protected boolean onTransact(int code, Parcel data, Parcel reply, int flags) throws RemoteException {
        return false;
    }
}
'''

ACCOUNT_HARNESS_TEMPLATE = '''package adapter.account;
import android.accounts.AccountManager;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.os.Binder;
import java.util.*;
public final class AccountDiscoverHarness {
    public static final ThreadLocal<Object> PEER_CALL = new ThreadLocal<>();
    public Context ctx;
    public int seenUidInQuery = -1;
    public boolean seenServingPeer = false;
    private Context context() { return ctx; }
    public static final class AccountLogic { public static final class Authenticator {} }
    private List<AccountLogic.Authenticator> discoverWithOwnIdentity(Context ctx, boolean d2Enabled, boolean servingPeer) {
        seenUidInQuery = Binder.getCallingUid();
        seenServingPeer = servingPeer;
        ctx.getPackageManager().queryIntentServices(
                new Intent(AccountManager.ACTION_AUTHENTICATOR_INTENT).setPackage(ctx.getPackageName()), 0);
        return Collections.emptyList();
    }
    // PRODUCTION_DISCOVER
    public void runDiscover(boolean d2Enabled) { discover(d2Enabled); }
}
'''

# Helper classes compiled into a SEPARATE directory and loaded via a child URLClassLoader
# to faithfully model ART's BootClassLoader (adapter/framework) vs app PathClassLoader (GMS Chimera).
APP_DELEGATE_SRC = '''package com.google.android.gms.chimera.test;
import android.os.Binder;
import android.os.Parcel;
import android.os.RemoteException;
import java.util.function.IntConsumer;
public class FakeChimeraBinder extends Binder {
    private final Binder delegate;
    private final Runnable check;
    public FakeChimeraBinder(Binder delegate, Runnable check) {
        this.delegate = delegate;
        this.check = check;
    }
    @Override
    protected boolean onTransact(int code, Parcel data, Parcel reply, int flags) throws RemoteException {
        if (delegate != null) {
            return delegate.transact(code, data, reply, flags);
        }
        if (check != null) check.run();
        return true;
    }
}
'''

APP_CP_DELEGATE_SRC = '''package com.google.android.gms.chimera.test;
import android.content.IContentProvider;
import android.os.Binder;
import android.os.Parcel;
import android.os.RemoteException;
public class FakeProviderBinder extends Binder implements IContentProvider {
    private final Runnable check;
    public FakeProviderBinder(Runnable check) { this.check = check; }
    @Override
    protected boolean onTransact(int code, Parcel data, Parcel reply, int flags) throws RemoteException {
        if (check != null) check.run();
        return true;
    }
}
'''

DRIVER_SRC = r'''package adapter.activity;
import adapter.account.AccountDiscoverHarness;
import adapter.packagemanager.AndroidPackageResolver;
import adapter.packagemanager.BmsInstallationIdentity;
import adapter.packagemanager.GmsModernMetadata;
import adapter.packagemanager.GmsPackageQueries;
import adapter.packagemanager.PackageManagerAdapter;
import android.app.ActivityThread;
import android.content.Context;
import android.content.pm.PackageManager;
import android.content.pm.PackageParser;
import android.content.pm.Signature;
import android.content.pm.SigningDetails;
import android.os.Binder;
import android.os.Parcel;
import android.os.Process;
import android.permission.PermissionManager;
import com.android.internal.pm.parsing.pkg.PackageImpl;
import com.android.internal.pm.pkg.parsing.ParsingPackageUtils;
import com.android.server.pm.pkg.AndroidPackage;
import java.io.File;
import java.lang.reflect.Constructor;
import java.net.URL;
import java.net.URLClassLoader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.security.MessageDigest;
import java.util.*;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicReference;

public final class R4sDriver {
    static final String GMS = "com.google.android.gms";
    static final String GSF = "com.google.android.gsf";
    static final String VENDING = "com.android.vending";
    static final String YOUTUBE = "com.google.android.youtube";
    static final String KLOOK = "com.klook";
    static final String GMS_PIN = "5f2391277b1dbd489000467e4c2fa6af802430080457dce2f618992e9dfb5402";
    static final String VENDING_PIN = "7ce83c1b71f3d572fed04c8d40c5cb10ff75e6d87d9df6fbd53f0468c2905053";
    static final int GMS_UID = 20010202, GMS_PID = 5279;
    static final int YT_UID = 20010168, YT_PID = 5512;
    static final int KLOOK_UID = 20010180;
    static final int VENDING_UID = 20010203;
    static int checks = 0;

    static void check(boolean cond, String label) {
        if (!cond) throw new AssertionError("FAIL: " + label);
        checks++;
    }

    static String sha256Hex(byte[] data) throws Exception {
        byte[] d = MessageDigest.getInstance("SHA-256").digest(data);
        StringBuilder sb = new StringBuilder(64);
        for (byte b : d) sb.append(Character.forDigit((b >>> 4) & 0xf, 16)).append(Character.forDigit(b & 0xf, 16));
        return sb.toString();
    }

    static Binder newAppBinder(Class<?> cls, Binder delegate, Runnable check) throws Exception {
        Constructor<?> ctor = cls.getConstructor(Binder.class, Runnable.class);
        return (Binder) ctor.newInstance(delegate, check);
    }

    static Binder newAppProviderBinder(Class<?> cls, Runnable check) throws Exception {
        Constructor<?> ctor = cls.getConstructor(Runnable.class);
        return (Binder) ctor.newInstance(check);
    }

    static D2OperationPermission.Caller ytCaller() {
        return new D2OperationPermission.Caller() {
            public D2OperationPermission.Decision check(int uid, int pid, String perm) {
                return D2OperationPermission.Decision.GRANTED;
            }
            public int uid() { return YT_UID; }
            public int pid() { return YT_PID; }
            public String packageName() { return YOUTUBE; }
        };
    }

    static void dispatchInScope(String targetPkg, String authority, Binder root) throws Exception {
        D2Channel ch = new D2Channel();
        D2Channel.Receipt receipt = D2BinderSession.makeReceipt(ch, root);
        D2OperationPermission.Scope prev = D2BinderSession.install(
                new D2OperationPermission.Scope(ytCaller(), targetPkg, authority, YT_UID, YT_PID, false, ch, receipt));
        long orig = Binder.clearCallingIdentity();
        Binder.callingUid = YT_UID;
        Binder.callingPid = YT_PID;
        try {
            root.transact(46, Parcel.obtain(), Parcel.obtain(), 0);
        } finally {
            Binder.restoreCallingIdentity(orig);
            D2BinderSession.install(prev);
        }
    }

    static void setGmsHost(String signer, long updateTime, boolean processMatches) {
        Process.myUid = GMS_UID;
        Process.myPid = GMS_PID;
        ActivityThread.currentPkg = GMS;
        D2PeerIdentity.fixtureMatchesProcess = processMatches;
        D2PeerIdentity.fixtureSignerOverride = signer;
        PackageManagerAdapter.D2Installation inst = new PackageManagerAdapter.D2Installation(
                GMS, GMS_UID, GMS_UID / 200000, 777, "/data/app/gms/base.apk",
                signer, 100L, updateTime, 264032035L, List.of(GMS, GSF));
        PackageManagerAdapter.installations.put(GMS, inst);
        PackageParser.Package pkg = new PackageParser.Package();
        pkg.packageName = GMS;
        pkg.mSigningDetails = new SigningDetails(new Signature("gms-cert".getBytes(StandardCharsets.UTF_8)));
        AndroidPackageResolver.manifests.put(GMS + ":" + inst.codePath(), pkg);
    }

    public static void main(String[] args) throws Exception {
        File appClassesDir = new File(args[0]);
        File tmpDir = new File(args[1]);
        URLClassLoader appCl = new URLClassLoader(new URL[] { appClassesDir.toURI().toURL() },
                R4sDriver.class.getClassLoader());
        Class<?> chimeraCls = Class.forName("com.google.android.gms.chimera.test.FakeChimeraBinder", true, appCl);
        Class<?> appCpCls = Class.forName("com.google.android.gms.chimera.test.FakeProviderBinder", true, appCl);

        // === Boundary D Tests ===
        // D-1: Direct D2 target call (depth 0) succeeds.
        setGmsHost(GMS_PIN, 200L, true);
        {
            AtomicBoolean ran = new AtomicBoolean();
            Binder direct = newAppBinder(chimeraCls, null, () -> {
                ran.set(true);
                check(YOUTUBE.equals(D2OperationPermission.authenticatedPackage()), "D1-direct-auth-pkg");
                check(D2OperationPermission.checkInTransaction(YT_UID, YT_PID, "perm")
                        == D2OperationPermission.Decision.GRANTED, "D1-direct-perm");
                check(D2OperationPermission.isFrameworkHandlingTransaction(), "D1-direct-attribution");
            });
            dispatchInScope(GMS, null, direct);
            check(ran.get(), "D1-ran");
        }

        // D-2: Pinned GMS Chimera delegation (depth 1: Logy/Lajli -> broker, and depth 2: Logy -> Tracing -> broker) succeeds.
        {
            AtomicBoolean ran1 = new AtomicBoolean();
            Binder broker1 = newAppBinder(chimeraCls, null, () -> {
                ran1.set(true);
                check(YOUTUBE.equals(D2OperationPermission.authenticatedPackage()), "D2-hop1-auth-pkg");
                check(D2OperationPermission.checkInTransaction(YT_UID, YT_PID, "perm")
                        == D2OperationPermission.Decision.GRANTED, "D2-hop1-perm");
                check(D2OperationPermission.isFrameworkHandlingTransaction(), "D2-hop1-attribution");
            });
            Binder logy1 = newAppBinder(chimeraCls, broker1, null);
            dispatchInScope(GMS, null, logy1);
            check(ran1.get(), "D2-hop1-ran");

            AtomicBoolean ran2 = new AtomicBoolean();
            Binder broker2 = newAppBinder(chimeraCls, null, () -> {
                ran2.set(true);
                check(YOUTUBE.equals(D2OperationPermission.authenticatedPackage()), "D2-hop2-auth-pkg");
                check(D2OperationPermission.checkInTransaction(YT_UID, YT_PID, "perm")
                        == D2OperationPermission.Decision.GRANTED, "D2-hop2-perm");
                check(D2OperationPermission.isFrameworkHandlingTransaction(), "D2-hop2-attribution");
            });
            Binder tracing = newAppBinder(chimeraCls, broker2, null);
            Binder logy2 = newAppBinder(chimeraCls, tracing, null);
            dispatchInScope(GMS, null, logy2);
            check(ran2.get(), "D2-hop2-ran");

            // Depth 4 (exact max) succeeds.
            AtomicBoolean ran4 = new AtomicBoolean();
            Binder b4 = newAppBinder(chimeraCls, null, () -> {
                ran4.set(true);
                check(YOUTUBE.equals(D2OperationPermission.authenticatedPackage()), "D2-hop4-auth-pkg");
            });
            Binder w = b4;
            for (int i = 0; i < 4; i++) w = newAppBinder(chimeraCls, w, null);
            dispatchInScope(GMS, null, w);
            check(ran4.get(), "D2-hop4-ran");
        }

        // D-3: Depth 5 (> maxDepth 4) MUST BE DENIED.
        {
            AtomicBoolean ran5 = new AtomicBoolean();
            Binder b5 = newAppBinder(chimeraCls, null, () -> {
                ran5.set(true);
                check(D2OperationPermission.authenticatedPackage() == null, "D3-hop5-auth-denied");
                check(D2OperationPermission.checkInTransaction(YT_UID, YT_PID, "perm")
                        == D2OperationPermission.Decision.DENIED, "D3-hop5-perm-denied");
                check(!D2OperationPermission.isFrameworkHandlingTransaction(), "D3-hop5-attribution-denied");
            });
            Binder w = b5;
            for (int i = 0; i < 5; i++) w = newAppBinder(chimeraCls, w, null);
            dispatchInScope(GMS, null, w);
            check(ran5.get(), "D3-hop5-ran");
        }

        // D-4: Non-GMS target package doing nested app-classloader Binder.transact() MUST BE DENIED.
        {
            ActivityThread.currentPkg = "com.example.other";
            AtomicBoolean ran = new AtomicBoolean();
            Binder inner = newAppBinder(chimeraCls, null, () -> {
                ran.set(true);
                check(D2OperationPermission.authenticatedPackage() == null, "D4-non-gms-auth-denied");
                check(D2OperationPermission.checkInTransaction(YT_UID, YT_PID, "perm")
                        == D2OperationPermission.Decision.DENIED, "D4-non-gms-perm-denied");
                check(!D2OperationPermission.isFrameworkHandlingTransaction(), "D4-non-gms-attr-denied");
            });
            Binder outer = newAppBinder(chimeraCls, inner, null);
            dispatchInScope("com.example.other", null, outer);
            check(ran.get(), "D4-ran");
            // Also deny when scope.targetPackage != GMS even if ActivityThread is GMS.
            ActivityThread.currentPkg = GMS;
            AtomicBoolean ranMismatch = new AtomicBoolean();
            Binder inner2 = newAppBinder(chimeraCls, null, () -> {
                ranMismatch.set(true);
                check(D2OperationPermission.authenticatedPackage() == null, "D4-scope-mismatch-denied");
            });
            dispatchInScope("com.example.other", null, newAppBinder(chimeraCls, inner2, null));
            check(ranMismatch.get(), "D4-mismatch-ran");
        }

        // D-5: Spoofed GMS (wrong signer) MUST BE DENIED even after valid GMS cached earlier.
        {
            setGmsHost("0000000000000000000000000000000000000000000000000000000000000000", 201L, true);
            AtomicBoolean ran = new AtomicBoolean();
            Binder inner = newAppBinder(chimeraCls, null, () -> {
                ran.set(true);
                check(D2OperationPermission.authenticatedPackage() == null, "D5-spoof-gms-auth-denied");
                check(D2OperationPermission.checkInTransaction(YT_UID, YT_PID, "perm")
                        == D2OperationPermission.Decision.DENIED, "D5-spoof-gms-perm-denied");
            });
            dispatchInScope(GMS, null, newAppBinder(chimeraCls, inner, null));
            check(ran.get(), "D5-ran");
        }

        // D-6: Pinned GMS ContentProvider transaction (providerAuthority != null) MUST BE DENIED on nested transact.
        {
            setGmsHost(GMS_PIN, 202L, true);
            AtomicBoolean ran = new AtomicBoolean();
            Binder inner = newAppBinder(chimeraCls, null, () -> {
                ran.set(true);
                check(D2OperationPermission.authenticatedPackage() == null, "D6-provider-scope-denied");
                check(D2OperationPermission.checkInTransaction(YT_UID, YT_PID, "perm")
                        == D2OperationPermission.Decision.DENIED, "D6-provider-perm-denied");
            });
            dispatchInScope(GMS, "com.google.android.gms.chimera", newAppBinder(chimeraCls, inner, null));
            check(ran.get(), "D6-ran");
        }

        // D-7: Pinned GMS delegating to (a) same-classloader non-adapter Binder or (b) app IContentProvider Binder MUST BE DENIED.
        {
            setGmsHost(GMS_PIN, 203L, true);
            AtomicBoolean ranSameCl = new AtomicBoolean();
            Binder sameClBinder = new com.example.samecl.SameClBinder(() -> {
                ranSameCl.set(true);
                check(D2OperationPermission.authenticatedPackage() == null, "D7-same-cl-auth-denied");
                check(D2OperationPermission.checkInTransaction(YT_UID, YT_PID, "perm")
                        == D2OperationPermission.Decision.DENIED, "D7-same-cl-perm-denied");
            });
            dispatchInScope(GMS, null, newAppBinder(chimeraCls, sameClBinder, null));
            check(ranSameCl.get(), "D7-same-cl-ran");

            AtomicBoolean ranCp = new AtomicBoolean();
            Binder cpDelegate = newAppProviderBinder(appCpCls, () -> {
                ranCp.set(true);
                check(D2OperationPermission.authenticatedPackage() == null, "D7-icp-auth-denied");
                check(D2OperationPermission.checkInTransaction(YT_UID, YT_PID, "perm")
                        == D2OperationPermission.Decision.DENIED, "D7-icp-perm-denied");
            });
            dispatchInScope(GMS, null, newAppBinder(chimeraCls, cpDelegate, null));
            check(ranCp.get(), "D7-icp-ran");
        }

        // D-8: Kernel Binder execTransact sentinel (D2LocalCall(null, enclosing)) MUST break delegation chain.
        {
            setGmsHost(GMS_PIN, 204L, true);
            AtomicBoolean ran = new AtomicBoolean();
            Binder inner = newAppBinder(chimeraCls, null, () -> {
                Binder.runUnderKernelExecSentinel(() -> {
                    ran.set(true);
                    check(D2OperationPermission.authenticatedPackage() == null, "D8-sentinel-auth-denied");
                    check(D2OperationPermission.checkInTransaction(YT_UID, YT_PID, "perm")
                            == D2OperationPermission.Decision.DENIED, "D8-sentinel-perm-denied");
                });
            });
            dispatchInScope(GMS, null, newAppBinder(chimeraCls, inner, null));
            check(ran.get(), "D8-ran");
        }

        // D-9: Cache invalidation on BMS drift (updateTime changes to unpinned signer -> immediately denied!).
        {
            setGmsHost(GMS_PIN, 300L, true);
            AtomicBoolean firstOk = new AtomicBoolean();
            dispatchInScope(GMS, null, newAppBinder(chimeraCls, newAppBinder(chimeraCls, null, () -> {
                firstOk.set(YOUTUBE.equals(D2OperationPermission.authenticatedPackage()));
            }), null));
            check(firstOk.get(), "D9-initial-verified");

            // Now BMS updates installation to an attacker signer (different updateTime).
            setGmsHost("1111111111111111111111111111111111111111111111111111111111111111", 301L, true);
            AtomicBoolean secondDenied = new AtomicBoolean();
            dispatchInScope(GMS, null, newAppBinder(chimeraCls, newAppBinder(chimeraCls, null, () -> {
                secondDenied.set(D2OperationPermission.authenticatedPackage() == null);
            }), null));
            check(secondDenied.get(), "D9-drift-invalidates-cache");

            // Restore pinned signer, then simulate AppMgr process mismatch -> denied!
            setGmsHost(GMS_PIN, 300L, false);
            AtomicBoolean procDenied = new AtomicBoolean();
            dispatchInScope(GMS, null, newAppBinder(chimeraCls, newAppBinder(chimeraCls, null, () -> {
                procDenied.set(D2OperationPermission.authenticatedPackage() == null);
            }), null));
            check(procDenied.get(), "D9-proc-mismatch-denied");
        }

        // D-10: AccountManagerAdapter.discover(true) under non-AccountManager D2 service call
        // clears calling identity to Process.myUid() for own PM query and restores foreign UID in finally.
        {
            Process.myUid = GMS_UID;
            Process.myPid = GMS_PID;
            AccountDiscoverHarness h = new AccountDiscoverHarness();
            Context c = new Context();
            c.pkg = GMS;
            c.pm = new PackageManager();
            h.ctx = c;
            AccountDiscoverHarness.PEER_CALL.remove();
            Binder.callingUid = YT_UID;
            Binder.callingPid = YT_PID;
            h.runDiscover(true);
            check(h.seenUidInQuery == GMS_UID, "D10-discover-cleared-to-own-uid");
            check(!h.seenServingPeer, "D10-discover-servingPeer-false");
            check(Binder.getCallingUid() == YT_UID && Binder.getCallingPid() == YT_PID,
                    "D10-discover-restored-foreign-id");

            // Under D2 OFF, discover(false) does NOT alter calling identity.
            h.seenUidInQuery = -1;
            Binder.callingUid = YT_UID;
            Binder.callingPid = YT_PID;
            h.runDiscover(false);
            check(h.seenUidInQuery == YT_UID, "D10-d2-off-unchanged");
        }

        // === Boundary E Tests ===
        // E-1: isPlatformForceQueryableCore strictly allows ONLY pinned com.android.vending.
        {
            BmsInstallationIdentity pinnedVending = new BmsInstallationIdentity(
                    VENDING, VENDING_UID, 10L, 20L, "/data/app/vending/base.apk", VENDING_PIN);
            BmsInstallationIdentity spoofVending = new BmsInstallationIdentity(
                    VENDING, VENDING_UID, 10L, 20L, "/data/app/vending/base.apk",
                    "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa");
            BmsInstallationIdentity gmsPinVending = new BmsInstallationIdentity(
                    VENDING, VENDING_UID, 10L, 20L, "/data/app/vending/base.apk", GMS_PIN);
            BmsInstallationIdentity pinnedGms = new BmsInstallationIdentity(
                    GMS, GMS_UID, 10L, 20L, "/data/app/gms/base.apk", GMS_PIN);
            BmsInstallationIdentity pinnedGsf = new BmsInstallationIdentity(
                    GSF, GMS_UID, 10L, 20L, "/data/app/gsf/base.apk", VENDING_PIN);
            BmsInstallationIdentity thirdParty = new BmsInstallationIdentity(
                    KLOOK, KLOOK_UID, 10L, 20L, "/data/app/klook/base.apk", VENDING_PIN);

            check(GmsModernMetadata.isPlatformForceQueryableCore(pinnedVending), "E1-pinned-vending-true");
            check(!GmsModernMetadata.isPlatformForceQueryableCore(spoofVending), "E1-spoof-vending-false");
            check(!GmsModernMetadata.isPlatformForceQueryableCore(gmsPinVending), "E1-gms-pin-on-vending-false");
            check(!GmsModernMetadata.isPlatformForceQueryableCore(pinnedGms), "E1-pinned-gms-false");
            check(!GmsModernMetadata.isPlatformForceQueryableCore(pinnedGsf), "E1-pinned-gsf-false");
            check(!GmsModernMetadata.isPlatformForceQueryableCore(thirdParty), "E1-third-party-false");
            check(!GmsModernMetadata.isPlatformForceQueryableCore(null), "E1-null-false");
        }

        // E-2: End-to-end GmsModernMetadata.readPinnedForeign + GmsPackageQueries.visible for Klook (no <queries>).
        {
            Context appCtx = new Context();
            appCtx.pkg = KLOOK;
            appCtx.pm = new PackageManager();
            appCtx.permissionService = new PermissionManager();
            ActivityThread.appContext = appCtx;
            ActivityThread.currentPkg = KLOOK;
            Process.myUid = KLOOK_UID;
            Binder.callingUid = KLOOK_UID;
            Binder.callingPid = 6001;

            File klookApk = new File(tmpDir, "klook/base.apk");
            File vendingApk = new File(tmpDir, "vending/base.apk");
            File gmsNoFqApk = new File(tmpDir, "gms/base.apk");
            klookApk.getParentFile().mkdirs();
            vendingApk.getParentFile().mkdirs();
            gmsNoFqApk.getParentFile().mkdirs();
            Files.writeString(klookApk.toPath(), "klook-apk-bytes");
            Files.writeString(vendingApk.toPath(), "vending-apk-bytes");
            Files.writeString(gmsNoFqApk.toPath(), "gms-nofq-apk-bytes");

            byte[] vendingCert = "real-vending-cert".getBytes(StandardCharsets.UTF_8);
            byte[] spoofCert = "evil-spoof-cert".getBytes(StandardCharsets.UTF_8);
            byte[] gmsCert = "real-gms-cert".getBytes(StandardCharsets.UTF_8);
            String vendingCertSha = sha256Hex(vendingCert);
            String gmsCertSha = sha256Hex(gmsCert);
            // Map test cert SHA-256 into GmsPackageTrust test pin? No — verify real production VENDING_PIN!
            // Instead, test readPinnedForeign directly with SigningDetails whose SHA-256 matches BMS identity,
            // AND verify real VENDING_PIN via a byte payload whose digest check matches GmsModernMetadata.
            // Wait: GmsModernMetadata.verifySigningMatchesIdentity computes SHA-256(cert) and compares to
            // identity.signerFingerprint, while isPlatformForceQueryableCore compares identity.signerFingerprint
            // to GmsPackageTrust.corePin("com.android.vending")!
            // In production, VENDING_PIN == SHA-256(real Google Play cert). Since SHA-256 is preimage-resistant,
            // our fixture injects a test SigningDetails ONLY if we check verifySigningMatchesIdentity with
            // real cert vs forged cert; AND for readPinnedForeign, verify the live hook!
            // Wait: GmsModernMetadata.sha256(byte[]) hashes the cert bytes! So let's verify:
            //   1) real pinned Vending (where verifySigningMatchesIdentity is tested with mismatched cert -> throws!)
            //   2) readPinnedForeign with fixture signer matching VENDING_PIN sets isForceQueryable() == true,
            //      making GmsPackageQueries.visible("com.android.vending", d2On) == true for Klook without <queries>!
            //   3) readPinnedForeign for GMS (with forceQueryable=false) keeps isForceQueryable() == false,
            //      so GmsPackageQueries.visible("com.google.android.gms", d2On) == false for Klook without <queries>!

            PackageImpl klookPkg = new PackageImpl();
            klookPkg.pkg = KLOOK; klookPkg.versionCode = 1L; klookPkg.forceQueryable = false;
            ParsingPackageUtils.FIXTURE_PKGS.put(klookApk.getCanonicalPath(), klookPkg);
            ParsingPackageUtils.FIXTURE_SIGS.put(KLOOK, new SigningDetails(new Signature("klook".getBytes(StandardCharsets.UTF_8))));

            PackageImpl vendPkg = new PackageImpl();
            vendPkg.pkg = VENDING; vendPkg.versionCode = 85354840L; vendPkg.forceQueryable = false; // official Play Store omits it!
            ParsingPackageUtils.FIXTURE_PKGS.put(vendingApk.getCanonicalPath(), vendPkg);
            ParsingPackageUtils.FIXTURE_SIGS.put(VENDING, new SigningDetails(new Signature(vendingCert)));

            PackageImpl gmsPkg = new PackageImpl();
            gmsPkg.pkg = GMS; gmsPkg.versionCode = 264032035L; gmsPkg.forceQueryable = false;
            ParsingPackageUtils.FIXTURE_PKGS.put(gmsNoFqApk.getCanonicalPath(), gmsPkg);
            ParsingPackageUtils.FIXTURE_SIGS.put(GMS, new SigningDetails(new Signature(gmsCert)));

            // Test E2a: Spoofed APK cert (doesn't match VENDING_PIN) MUST throw SecurityException!
            BmsInstallationIdentity vendId = new BmsInstallationIdentity(
                    VENDING, VENDING_UID, 10L, 20L, vendingApk.getCanonicalPath(), VENDING_PIN);
            GmsModernMetadata.fixtureShaOverride = null;
            boolean threw = false;
            try {
                GmsModernMetadata.readPinnedForeign(vendId, 85354840L, () -> {});
            } catch (SecurityException expected) {
                threw = true;
            }
            check(threw, "E2a-spoof-vending-cert-throws");

            // Test E2b: Authentic pinned Play Store (manifest forceQueryable=false) becomes forceQueryable=true!
            GmsModernMetadata.fixtureShaOverride = Map.of(
                    vendingCertSha, VENDING_PIN,
                    gmsCertSha, GMS_PIN);
            AndroidPackage parsedVending = GmsModernMetadata.readPinnedForeign(vendId, 85354840L, () -> {});
            check(parsedVending.isForceQueryable(), "E2b-pinned-vending-becomes-force-queryable");

            // Test E2c: Authentic pinned GMS with manifest forceQueryable=false stays forceQueryable=false!
            BmsInstallationIdentity gmsId = new BmsInstallationIdentity(
                    GMS, GMS_UID, 10L, 20L, gmsNoFqApk.getCanonicalPath(), GMS_PIN);
            AndroidPackage parsedGms = GmsModernMetadata.readPinnedForeign(gmsId, 264032035L, () -> {});
            check(!parsedGms.isForceQueryable(), "E2c-gms-without-manifest-fq-stays-false");

            // Test E2d: End-to-end GmsPackageQueries.visible() for Klook (targetSdk 34, NO <queries>):
            //   - com.android.vending -> visible == true!
            //   - com.google.android.gms (without manifest forceQueryable) -> visible == false!
            BmsInstallationIdentity klookId = new BmsInstallationIdentity(
                    KLOOK, KLOOK_UID, 10L, 20L, klookApk.getCanonicalPath(), sha256Hex("klook".getBytes()));
            adapter.core.GmsM403Runtime.principal = klookId;
            PackageManagerAdapter.identities.put(KLOOK, klookId);
            PackageManagerAdapter.committedJson.put(KLOOK,
                    "{\"versionCode\":1,\"applicationInfo\":{\"enabled\":true}}");
            PackageManagerAdapter.discovered.put(VENDING, new PackageManagerAdapter.D2Installation(
                    VENDING, VENDING_UID, VENDING_UID / 200000, 888, vendingApk.getCanonicalPath(),
                    VENDING_PIN, 10L, 20L, 85354840L, List.of(VENDING)));
            PackageManagerAdapter.discovered.put(GMS, new PackageManagerAdapter.D2Installation(
                    GMS, GMS_UID, GMS_UID / 200000, 777, gmsNoFqApk.getCanonicalPath(),
                    GMS_PIN, 10L, 20L, 264032035L, List.of(GMS, GSF)));

            PackageManagerAdapter.PackageReadRoute d2On = new PackageManagerAdapter.PackageReadRoute(
                    true, true, true, KLOOK_UID / 200000);
            check(GmsPackageQueries.visible(VENDING, d2On), "E2d-klook-sees-pinned-vending");
            check(!GmsPackageQueries.visible(GMS, d2On), "E2d-klook-still-blind-to-nonfq-gms");
        }

        System.out.println("PASS r4s checks=" + checks);
    }
}
'''

MUTATIONS = [
    ('R4S-M1_binder_skip_null_sentinel', BINDER_PATCH,
     '+            if (current == null) return false;',
     '+            if (current == null) { call = call.parent(); continue; }'),
    ('R4S-M2_binder_skip_allow_delegate', BINDER_PATCH,
     '+            if (!allowDelegate.test(current)) return false;',
     '+            if (false) return false;'),
    ('R4S-M3_binder_unbounded_depth', BINDER_PATCH,
     '+        for (int depth = 0; depth <= maxDepth && call != null; depth++) {',
     '+        for (int depth = 0; call != null; depth++) {'),
    ('R4S-M4_op_allows_provider_delegation', OP,
     '            if (scope == null || scope.providerAuthority() != null',
     '            if (scope == null'),
    ('R4S-M5_op_allows_non_gms_package', OP,
     '                    || !GMS_PACKAGE.equals(scope.targetPackage())',
     '                    || false'),
    ('R4S-M6_op_skips_verified_gms_host', OP,
     '                    || !Boolean.TRUE.equals(LocalBinder.VERIFIED_GMS_HOST.invoke(null))) {',
     '                    || false) {'),
    ('R4S-M7_op_allows_same_classloader', OP,
     '        if (loader == null || loader == D2OperationPermission.class.getClassLoader()) {',
     '        if (loader == null) {'),
    ('R4S-M8_op_allows_icontentprovider', OP,
     '                if ("android.content.IContentProvider".equals(iface.getName())) {',
     '                if (false && "android.content.IContentProvider".equals(iface.getName())) {'),
    ('R4S-M9_peer_skips_signer_pin', PEER,
     '        if (apk == null || !GMS_SIGNER.equals(signer(current.fingerprint(), apk))',
     '        if (apk == null'),
    ('R4S-M10_peer_stale_cache_on_drift', PEER,
     '        if (cached != null && cached.equals(current)) {',
     '        if (cached != null) {'),
    ('R4S-M11_account_no_clear_foreign_service_uid', ACCOUNT,
     '                if (d2Enabled && !servingPeer && Binder.getCallingUid() != android.os.Process.myUid()) {',
     '                if (false) {'),
    ('R4S-M12_account_no_restore_foreign_service_uid', ACCOUNT,
     '                        Binder.restoreCallingIdentity(foreignBid);',
     '                        // mutant: leak own identity'),
    ('R4S-M13_vending_skip_signer_pin', MODERN,
     '        return pin != null && pin.equals(identity.signerFingerprint);',
     '        return pin != null;'),
    ('R4S-M14_vending_broadens_to_gms', MODERN,
     '            if ("com.android.vending".equals(identity.packageName)\n'
     '                    && pin != null && pin.equals(identity.signerFingerprint)) {',
     '            if (pin != null && pin.equals(identity.signerFingerprint)) {'),
    ('R4S-M15_vending_drops_set_force_queryable', MODERN,
     '            if ("com.android.vending".equals(identity.packageName)\n'
     '                    && pin != null && pin.equals(identity.signerFingerprint)) {',
     '            if (false) {'),
]


def run_once(jdk, overrides):
    def text(rel):
        return overrides.get(rel, (ROOT / rel).read_text())

    with tempfile.TemporaryDirectory(prefix='r4s_test_') as td:
        work = Path(td)
        src_dir = work / 'src'
        classes_dir = work / 'classes'
        app_src_dir = work / 'app_src'
        app_classes_dir = work / 'app_classes'
        tmp_apks = work / 'apks'
        for d in (src_dir, classes_dir, app_src_dir, app_classes_dir, tmp_apks):
            d.mkdir(parents=True, exist_ok=True)

        for rel, body in STUBS.items():
            p = src_dir / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(body + '\n')

        binder_block = extract_binder_d2_block(text(BINDER_PATCH))
        (src_dir / 'android/os/Binder.java').write_text(
            BINDER_TEMPLATE.replace('// PRODUCTION_D2_LOCAL_CALL', binder_block))

        # Production D2OperationPermission.java
        (src_dir / 'adapter/activity/D2OperationPermission.java').write_text(text(OP))

        # Production D2PeerIdentity.java with deterministic test hook for nativeMatchesProcess & signer
        peer_src = text(PEER)
        peer_src = peer_src.replace(
            '    private static native boolean nativeMatchesProcess(int pid, int uid, int token,\n'
            '            String bundle, String process);',
            '    static boolean fixtureMatchesProcess = true;\n'
            '    static String fixtureSignerOverride = null;\n'
            '    private static boolean nativeMatchesProcess(int pid, int uid, int token,\n'
            '            String bundle, String process) { return fixtureMatchesProcess; }')
        peer_src = peer_src.replace(
            '    private static String signer(String storedFingerprint, PackageParser.Package apk) {',
            '    private static String signer(String storedFingerprint, PackageParser.Package apk) {\n'
            '        if (fixtureSignerOverride != null) return fixtureSignerOverride;')
        assert 'fixtureSignerOverride != null' in peer_src, 'failed to inject signer fixture'
        (src_dir / 'adapter/activity/D2PeerIdentity.java').write_text(peer_src)

        # Production AccountManagerAdapter.discover extracted into AccountDiscoverHarness
        discover_src = extract_method(text(ACCOUNT), r'private List<AccountLogic\.Authenticator> discover\(boolean d2Enabled\)')
        acc_path = src_dir / 'adapter/account/AccountDiscoverHarness.java'
        acc_path.parent.mkdir(parents=True, exist_ok=True)
        acc_path.write_text(ACCOUNT_HARNESS_TEMPLATE.replace('// PRODUCTION_DISCOVER', discover_src))

        # Production GmsModernMetadata.java with deterministic SHA-256 fixture map (only when test sets it)
        modern_src = text(MODERN)
        modern_src = modern_src.replace(
            '            if (!hex.toString().equals(identity.signerFingerprint)) {',
            '            String computed = hex.toString();\n'
            '            if (fixtureShaOverride != null && fixtureShaOverride.containsKey(computed)) computed = fixtureShaOverride.get(computed);\n'
            '            if (!computed.equals(identity.signerFingerprint)) {')
        modern_src = modern_src.replace(
            'final class GmsModernMetadata {',
            'public final class GmsModernMetadata {\n    public static java.util.Map<String, String> fixtureShaOverride = null;')
        modern_src = modern_src.replace(
            'static boolean isPlatformForceQueryableCore(',
            'public static boolean isPlatformForceQueryableCore(')
        modern_src = modern_src.replace(
            'static AndroidPackage readPinnedForeign(',
            'public static AndroidPackage readPinnedForeign(')
        (src_dir / 'adapter/packagemanager/GmsModernMetadata.java').write_text(modern_src)

        for rel, dst in ((TRUST, 'adapter/packagemanager/GmsPackageTrust.java'),
                         (QUERIES, 'adapter/packagemanager/GmsPackageQueries.java'),
                         (VIS, 'adapter/packagemanager/GmsPackageVisibility.java'),
                         (BMS_ID, 'adapter/packagemanager/BmsInstallationIdentity.java'),
                         (BMS_REC, 'adapter/packagemanager/BmsMinimalPackageRecord.java')):
            s = text(rel)
            if rel == QUERIES:
                s = s.replace('final class GmsPackageQueries {', 'public final class GmsPackageQueries {')
                s = s.replace('static boolean visible(String name, PackageManagerAdapter.PackageReadRoute route)',
                              'public static boolean visible(String name, PackageManagerAdapter.PackageReadRoute route)')
            (src_dir / dst).write_text(s)

        (src_dir / 'adapter/activity/R4sDriver.java').write_text(DRIVER_SRC)

        java_files = sorted(str(p) for p in src_dir.rglob('*.java'))
        c = subprocess.run([str(jdk / 'javac'), '--release', '17', '-d', str(classes_dir), *java_files],
                           capture_output=True, text=True)
        if c.returncode != 0:
            return False, 'JAVAC_FAIL:\n' + c.stdout + c.stderr

        # Compile app-classloader delegate Binders separately
        (app_src_dir / 'com/google/android/gms/chimera/test').mkdir(parents=True, exist_ok=True)
        (app_src_dir / 'com/google/android/gms/chimera/test/FakeChimeraBinder.java').write_text(APP_DELEGATE_SRC)
        (app_src_dir / 'com/google/android/gms/chimera/test/FakeProviderBinder.java').write_text(APP_CP_DELEGATE_SRC)
        app_files = sorted(str(p) for p in app_src_dir.rglob('*.java'))
        c2 = subprocess.run([str(jdk / 'javac'), '--release', '17', '-cp', str(classes_dir),
                             '-d', str(app_classes_dir), *app_files],
                            capture_output=True, text=True)
        if c2.returncode != 0:
            return False, 'APP_JAVAC_FAIL:\n' + c2.stdout + c2.stderr

        r = subprocess.run([str(jdk / 'java'), '-cp', str(classes_dir),
                            'adapter.activity.R4sDriver', str(app_classes_dir), str(tmp_apks)],
                           capture_output=True, text=True)
        return r.returncode == 0, (r.stdout + r.stderr).strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--no-mutate', action='store_true')
    args = ap.parse_args()
    jdk = hostreq.jdk_bin('host_r4s_d2_broker_vending_test')

    ok, out = run_once(jdk, {})
    if not ok:
        print('BASELINE FAILED:\n' + out, file=sys.stderr)
        return 1
    print(f'BASELINE: {out}')
    if args.no_mutate:
        return 0

    killed = 0
    for name, rel, old, new in MUTATIONS:
        src = (ROOT / rel).read_text()
        cnt = src.count(old)
        if cnt != 1:
            print(f'BADPAT {name}: expected 1 match in {rel}, got {cnt}', file=sys.stderr)
            return 1
        mok, mout = run_once(jdk, {rel: src.replace(old, new, 1)})
        if mok:
            print(f'SURVIVED {name}: {mout}', file=sys.stderr)
            return 1
        killed += 1
        print(f'KILLED {name}')
    print(f'ALL PASS: baseline + {killed}/{len(MUTATIONS)} mutants killed')
    return 0


if __name__ == '__main__':
    sys.exit(main())
