#!/usr/bin/env python3
# host-suite: darwin-safe
"""Round r5w host & mutation tests for:
  1. ActivityManagerAdapter.revokeUriPermission own-authority verified no-op
     (rescues ibisPaint X startup crash while keeping grantUriPermission,
     checkUriPermission, foreign/unknown/cross-user/D2/non-content fail-closed).
  2. EmptyMediaStoreProvider + ContentProviderRegistry read-only 0-row MediaStore
     fallback for ordinary apps on IncompleteProviderCatalogue (rescues SketchBook
     startup crash with zero OH DataShare bridge and zero P27 weakening).
  3. PlatformCompatLogic ("platform_compat").
  4. AutofillLogic ("autofill").
  5. VoiceInteractionLogic ("voiceinteraction").
  6. LegacyPermissionLogic ("legacy_permission").

Run:
  python3 tool/tests/host_r5w_uri_revoke_empty_media_compat_autofill_voice_legacy_test.py --selftest-mutations
"""
from __future__ import annotations

import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq

ROOT = Path(__file__).resolve().parents[2]
if "--source-root" in sys.argv:
    ROOT = Path(sys.argv[sys.argv.index("--source-root") + 1]).resolve()

AMS = "src/framework/app-bridge/activity/java/ActivityManagerAdapter.java"
REG = "src/framework/app-bridge/contentprovider/java/ContentProviderRegistry.java"
EMPTY_MEDIA = "src/framework/app-bridge/contentprovider/java/EmptyMediaStoreProvider.java"
COMPAT = "src/framework/app-bridge/compat/java/PlatformCompatLogic.java"
AUTOFILL = "src/framework/app-bridge/autofill/java/AutofillLogic.java"
VOICE = "src/framework/app-bridge/voiceinteraction/java/VoiceInteractionLogic.java"
LEGACY = "src/framework/app-bridge/package-manager/java/LegacyPermissionLogic.java"


def extract_method(text: str, signature: str) -> str:
    start = text.index(signature)
    tok = re.compile(r'//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'')
    clean = tok.sub(lambda m: " " * len(m.group()), text)
    brace = clean.index("{", start)
    depth = 0
    for i in range(brace, len(clean)):
        if clean[i] == "{":
            depth += 1
        elif clean[i] == "}":
            depth -= 1
            if depth == 0:
                return text[start : i + 1]
    raise AssertionError(f"Unbalanced braces for {signature}")


MUTANTS = [
    # --- 1. Own-authority revokeUriPermission ---
    (
        "M01_revoke_skip_uid_check",
        AMS,
        "if (callingUid == myUid\n",
        "if (true\n",
    ),
    (
        "M02_revoke_skip_pid_check",
        AMS,
        "&& android.os.Binder.getCallingPid() == android.os.Process.myPid()\n",
        "&& true\n",
    ),
    (
        "M03_revoke_skip_d2_scope_check",
        AMS,
        "&& !adapter.activity.D2OperationPermission.hasOperationScope()\n",
        "&& true\n",
    ),
    (
        "M04_revoke_skip_scheme_check",
        AMS,
        "&& schemeOk && rawAuth != null && !rawAuth.isEmpty()) {",
        "&& true && rawAuth != null && !rawAuth.isEmpty()) {",
    ),
    (
        "M05_revoke_skip_user_check",
        AMS,
        "if (userOk && !auth.isEmpty()) {",
        "if (true && !auth.isEmpty()) {",
    ),
    (
        "M06_revoke_skip_embedded_user_check",
        AMS,
        "if (embUser != ownUser && embUser != 0) userOk = false;",
        "if (false) userOk = false;",
    ),
    (
        "M07_revoke_skip_declared_owner_check",
        AMS,
        ".findDeclaredProvider(own.packageName, auth) != null) {",
        ".findDeclaredProvider(own.packageName, auth) != null || true) {",
    ),
    (
        "M08_grant_weakened_to_noop",
        AMS,
        'if (adapter.core.GmsM403Flags.content()) throw new SecurityException("URI grant authority UNKNOWN");\n        logStub("grantUriPermission"',
        'if (false) throw new SecurityException("URI grant authority UNKNOWN");\n        logStub("grantUriPermission"',
    ),
    # --- 2. EmptyMediaStoreProvider & registry fallback ---
    (
        "M09_media_fallback_any_authority",
        REG,
        'if ("media".equals(authority) && adapter.core.GmsM403Flags.content()',
        'if (authority != null && adapter.core.GmsM403Flags.content()',
    ),
    (
        "M10_media_fallback_non_ordinary_caller",
        REG,
        "&& adapter.packagemanager.GmsProviderDirectory.ordinaryAcquisition()) {",
        "&& true) {",
    ),
    (
        "M11_media_fallback_ignore_self_declared",
        REG,
        'if (adapter.packagemanager.AndroidPackageResolver.findCurrentDeclaredProvider("media") != null) {\n                return null;',
        'if (false) {\n                return null;',
    ),
    (
        "M12_media_fallback_ignore_non_catalogue_error",
        REG,
        "} catch (RuntimeException | LinkageError otherFailure) {\n            return null;",
        "} catch (RuntimeException | LinkageError otherFailure) {\n            incompleteCatalogue = true;",
    ),
    (
        "M13_empty_media_accept_non_media_uri",
        EMPTY_MEDIA,
        "if (uri == null || !isMediaAuthority(uri.getAuthority())) {\n            return null;",
        "if (uri == null) {\n            return null;",
    ),
    (
        "M14_empty_media_grant_uri_perm",
        EMPTY_MEDIA,
        "return PackageManager.PERMISSION_DENIED;",
        "return 0;",
    ),
    (
        "M15_empty_media_exported_true",
        EMPTY_MEDIA,
        "info.exported = false;",
        "info.exported = true;",
    ),
    # --- 3. PlatformCompatLogic ---
    (
        "M16_compat_skip_cross_user",
        COMPAT,
        "if (userId != own && userId != 0) {",
        "if (false) {",
    ),
    (
        "M17_compat_skip_foreign_pkg",
        COMPAT,
        "if (own == null || !own.equals(packageName)) {",
        "if (false) {",
    ),
    (
        "M18_compat_skip_foreign_uid",
        COMPAT,
        "if (uid != mHost.myUid()) {",
        "if (false) {",
    ),
    (
        "M19_compat_invert_local_eval",
        COMPAT,
        'enforceOwnPackage(packageName, "isChangeEnabledByPackageName");\n        return mHost.isChangeEnabledLocal(changeId);',
        'enforceOwnPackage(packageName, "isChangeEnabledByPackageName");\n        return !mHost.isChangeEnabledLocal(changeId);',
    ),
    # --- 4. AutofillLogic ---
    (
        "M20_autofill_skip_cross_user",
        AUTOFILL,
        "if (userId != own && userId != 0) {",
        "if (false) {",
    ),
    (
        "M21_autofill_enable_client_flags",
        AUTOFILL,
        "public static final int RESULT_DISABLED = 0;",
        "public static final int RESULT_DISABLED = 1;",
    ),
    (
        "M22_autofill_start_session_valid_id",
        AUTOFILL,
        "return NO_SESSION;",
        "return 1;",
    ),
    # --- 5. VoiceInteractionLogic ---
    (
        "M23_voice_report_assist_supported",
        VOICE,
        "public boolean activeServiceSupportsAssist() {\n        return false;",
        "public boolean activeServiceSupportsAssist() {\n        return true;",
    ),
    (
        "M23b_voice_notify_activity_throws",
        VOICE,
        "    public void notifyActivityEventChanged() {\n        // Honest 0-service no-op.\n    }",
        "    public void notifyActivityEventChanged() {\n        rejectPrivileged(\"notifyActivityEventChanged\");\n    }",
    ),
    # --- 6. LegacyPermissionLogic ---
    (
        "M24_legacy_grant_device_id",
        LEGACY,
        "public int checkDeviceIdentifierAccess(String packageName, String message,\n            String callingFeatureId, int pid, int uid) {\n        return PERMISSION_DENIED;",
        "public int checkDeviceIdentifierAccess(String packageName, String message,\n            String callingFeatureId, int pid, int uid) {\n        return 0;",
    ),
    (
        "M25_legacy_grant_phone_number",
        LEGACY,
        "public int checkPhoneNumberAccess(String packageName, String message,\n            String callingFeatureId, int pid, int uid) {\n        return PERMISSION_DENIED;",
        "public int checkPhoneNumberAccess(String packageName, String message,\n            String callingFeatureId, int pid, int uid) {\n        return 0;",
    ),
]


STUB_FILES = {
    "android/os/IBinder.java": "package android.os; public interface IBinder {}",
    "android/os/RemoteException.java": "package android.os; public class RemoteException extends Exception {}",
    "android/os/Binder.java": """package android.os;
public class Binder implements IBinder {
    public static int uid = 20010502;
    public static int pid = 4200;
    public static int getCallingUid() { return uid; }
    public static int getCallingPid() { return pid; }
}""",
    "android/os/Process.java": """package android.os;
public class Process {
    public static int myUidVal = 20010502;
    public static int myPidVal = 4200;
    public static int myUid() { return myUidVal; }
    public static int myPid() { return myPidVal; }
}""",
    "android/os/UserHandle.java": """package android.os;
public class UserHandle {
    public static final int USER_CURRENT = -2;
    public static final int USER_CURRENT_OR_SELF = -3;
    public static int getUserId(int uid) { return uid / 100000; }
}""",
    "android/os/Bundle.java": "package android.os; public class Bundle {}",
    "android/os/ICancellationSignal.java": "package android.os; public interface ICancellationSignal {}",
    "android/os/ParcelFileDescriptor.java": "package android.os; public class ParcelFileDescriptor {}",
    "android/os/RemoteCallback.java": """package android.os;
public class RemoteCallback {
    public int calls;
    public Bundle last;
    public void sendResult(Bundle b) { calls++; last = b; }
}""",
    "android/app/IApplicationThread.java": "package android.app; public interface IApplicationThread {}",
    "android/net/Uri.java": """package android.net;
public class Uri {
    private final String raw;
    private final String auth;
    public Uri(String raw, String auth) { this.raw = raw; this.auth = auth; }
    public String getAuthority() { return auth; }
    @Override public String toString() { return raw; }
}""",
    "android/content/AttributionSource.java": "package android.content; public class AttributionSource {}",
    "android/content/ContentValues.java": "package android.content; public class ContentValues {}",
    "android/content/ContentProviderOperation.java": "package android.content; public class ContentProviderOperation {}",
    "android/content/ContentProviderResult.java": "package android.content; public class ContentProviderResult {}",
    "android/content/IContentProvider.java": "package android.content; public interface IContentProvider {}",
    "android/content/ContentProviderNative.java": """package android.content;
import android.content.res.AssetFileDescriptor;
import android.database.Cursor;
import android.net.Uri;
import android.os.*;
import java.io.FileNotFoundException;
import java.util.ArrayList;
public abstract class ContentProviderNative implements IContentProvider {
    public abstract Cursor query(AttributionSource a, Uri u, String[] p, Bundle q, ICancellationSignal c);
    public abstract String getType(AttributionSource a, Uri u);
    public abstract void getTypeAsync(AttributionSource a, Uri u, RemoteCallback cb);
    public abstract void getTypeAnonymousAsync(Uri u, RemoteCallback cb);
    public abstract Uri insert(AttributionSource a, Uri u, ContentValues v, Bundle e);
    public abstract int bulkInsert(AttributionSource a, Uri u, ContentValues[] v);
    public abstract int delete(AttributionSource a, Uri u, Bundle e);
    public abstract int update(AttributionSource a, Uri u, ContentValues v, Bundle e);
    public abstract ParcelFileDescriptor openFile(AttributionSource a, Uri u, String m, ICancellationSignal s) throws FileNotFoundException;
    public abstract AssetFileDescriptor openAssetFile(AttributionSource a, Uri u, String m, ICancellationSignal s) throws FileNotFoundException;
    public abstract ContentProviderResult[] applyBatch(AttributionSource a, String auth, ArrayList<ContentProviderOperation> ops);
    public abstract Bundle call(AttributionSource a, String auth, String m, String arg, Bundle e);
    public abstract String[] getStreamTypes(AttributionSource a, Uri u, String f);
    public abstract AssetFileDescriptor openTypedAssetFile(AttributionSource a, Uri u, String f, Bundle o, ICancellationSignal s) throws FileNotFoundException;
    public abstract ICancellationSignal createCancellationSignal();
    public abstract Uri canonicalize(AttributionSource a, Uri u);
    public abstract void canonicalizeAsync(AttributionSource a, Uri u, RemoteCallback cb);
    public abstract Uri uncanonicalize(AttributionSource a, Uri u);
    public abstract void uncanonicalizeAsync(AttributionSource a, Uri u, RemoteCallback cb);
    public abstract boolean refresh(AttributionSource a, Uri u, Bundle e, ICancellationSignal s);
    public abstract int checkUriPermission(AttributionSource a, Uri u, int uid, int modeFlags);
    public abstract String getProviderName();
}""",
    "android/content/res/AssetFileDescriptor.java": "package android.content.res; public class AssetFileDescriptor {}",
    "android/database/Cursor.java": """package android.database;
public interface Cursor {
    int getCount();
    String[] getColumnNames();
    int getColumnIndex(String col);
    void close();
}""",
    "android/database/MatrixCursor.java": """package android.database;
public class MatrixCursor implements Cursor {
    private final String[] cols;
    public MatrixCursor(String[] cols, int cap) { this.cols = cols; }
    @Override public int getCount() { return 0; }
    @Override public String[] getColumnNames() { return cols; }
    @Override public int getColumnIndex(String col) {
        for (int i = 0; i < cols.length; i++) if (cols[i].equals(col)) return i;
        return -1;
    }
    @Override public void close() {}
}""",
    "android/content/pm/PackageManager.java": "package android.content.pm; public class PackageManager { public static final int PERMISSION_DENIED = -1; }",
    "android/content/pm/ApplicationInfo.java": "package android.content.pm; public class ApplicationInfo { public String packageName; public String processName; public int uid; }",
    "android/content/pm/ProviderInfo.java": "package android.content.pm; public class ProviderInfo { public String authority; public String name; public boolean exported; public String processName; public String packageName; public ApplicationInfo applicationInfo; }",
    "android/app/ContentProviderHolder.java": """package android.app;
import android.content.IContentProvider;
import android.content.pm.ProviderInfo;
public class ContentProviderHolder {
    public ProviderInfo info;
    public IContentProvider provider;
    public boolean noReleaseNeeded;
    public ContentProviderHolder(ProviderInfo i) { info = i; }
}""",
    "adapter/core/AdapterLog.java": """package adapter.core;
public class AdapterLog {
    public static void partial(String t, String m) {}
    public static void w(String t, String m) {}
    public static void d(String t, String m) {}
    public static void i(String t, String m) {}
}""",
    "adapter/core/GmsM403Flags.java": """package adapter.core;
public class GmsM403Flags {
    public static boolean on = true;
    public static boolean content() { return on; }
}""",
    "adapter/packagemanager/BmsInstallationIdentity.java": """package adapter.packagemanager;
public class BmsInstallationIdentity {
    public final String packageName;
    public final int uid;
    public BmsInstallationIdentity(String p, int u) { packageName = p; uid = u; }
}""",
    "adapter/core/GmsM403Runtime.java": """package adapter.core;
import adapter.packagemanager.BmsInstallationIdentity;
public class GmsM403Runtime {
    public static BmsInstallationIdentity own = new BmsInstallationIdentity("jp.ne.ibis.ibispaintx.app", 20010502);
    public static RuntimeException fail;
    public static BmsInstallationIdentity principal() {
        if (fail != null) throw fail;
        return own;
    }
}""",
    "adapter/activity/D2OperationPermission.java": """package adapter.activity;
public class D2OperationPermission {
    public static boolean scoped = false;
    public static boolean hasOperationScope() { return scoped; }
}""",
    "adapter/packagemanager/AndroidPackageResolver.java": """package adapter.packagemanager;
import android.content.pm.ProviderInfo;
import java.util.HashSet;
import java.util.Set;
public class AndroidPackageResolver {
    public static final Set<String> ownDeclared = new HashSet<>();
    public static boolean currentDeclaresMedia = false;
    public static RuntimeException currentThrow;
    public static ProviderInfo findDeclaredProvider(String pkg, String auth) {
        if ("jp.ne.ibis.ibispaintx.app".equals(pkg) && ownDeclared.contains(auth)) {
            ProviderInfo pi = new ProviderInfo();
            pi.authority = auth;
            pi.packageName = pkg;
            return pi;
        }
        return null;
    }
    public static ProviderInfo findCurrentDeclaredProvider(String auth) {
        if (currentThrow != null) throw currentThrow;
        if (currentDeclaresMedia && "media".equals(auth)) {
            ProviderInfo pi = new ProviderInfo();
            pi.authority = auth;
            return pi;
        }
        return null;
    }
}""",
    "adapter/packagemanager/GmsProviderDirectory.java": """package adapter.packagemanager;
public class GmsProviderDirectory {
    public static final class IncompleteProviderCatalogue extends IllegalStateException {
        public IncompleteProviderCatalogue() { super("incomplete"); }
    }
    public static final class Resolved {}
    public static boolean ordinary = true;
    public static int resolveMode = 0; // 0=Incomplete, 1=ResolvedOwner, 2=NonCatalogueISE, 3=NullAbsent
    public static boolean ordinaryAcquisition() { return ordinary; }
    public static Resolved resolve(String auth) {
        if (resolveMode == 0) throw new IncompleteProviderCatalogue();
        if (resolveMode == 1) return new Resolved();
        if (resolveMode == 2) throw new IllegalStateException("bms read error");
        return null;
    }
}""",
}

HARNESS = """import adapter.activity.D2OperationPermission;
import adapter.activity.RevokeProbe;
import adapter.autofill.AutofillLogic;
import adapter.compat.PlatformCompatLogic;
import adapter.contentprovider.EmptyMediaStoreProvider;
import adapter.contentprovider.RegistryMediaProbe;
import adapter.core.GmsM403Flags;
import adapter.core.GmsM403Runtime;
import adapter.packagemanager.AndroidPackageResolver;
import adapter.packagemanager.BmsInstallationIdentity;
import adapter.packagemanager.GmsProviderDirectory;
import adapter.packagemanager.LegacyPermissionLogic;
import adapter.voiceinteraction.VoiceInteractionLogic;
import android.app.ContentProviderHolder;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.database.Cursor;
import android.net.Uri;
import android.os.Binder;
import android.os.Process;
import android.os.RemoteCallback;
import android.os.UserHandle;
import java.io.FileNotFoundException;
import java.util.Arrays;

public class R5wTestRunner {
    static int passed = 0;
    static int failed = 0;

    static void check(String name, boolean cond) {
        if (cond) {
            passed++;
        } else {
            failed++;
            System.out.println("FAIL: " + name);
        }
    }

    interface Throwing { void run() throws Exception; }

    static void expectSec(String name, Throwing t) {
        try {
            t.run();
            failed++;
            System.out.println("FAIL (expected SecurityException): " + name);
        } catch (SecurityException ok) {
            passed++;
        } catch (Exception other) {
            failed++;
            System.out.println("FAIL (wrong exception " + other + "): " + name);
        }
    }

    static void expectIae(String name, Throwing t) {
        try {
            t.run();
            failed++;
            System.out.println("FAIL (expected IllegalArgumentException): " + name);
        } catch (IllegalArgumentException ok) {
            passed++;
        } catch (Exception other) {
            failed++;
            System.out.println("FAIL (wrong exception " + other + "): " + name);
        }
    }

    public static void main(String[] args) throws Exception {
        testRevokeUriPermission();
        testEmptyMediaStore();
        testPlatformCompat();
        testAutofill();
        testVoiceInteraction();
        testLegacyPermission();
        System.out.println("passed=" + passed + " failed=" + failed);
        if (failed > 0) System.exit(1);
    }

    static void testRevokeUriPermission() throws Exception {
        RevokeProbe p = new RevokeProbe();
        GmsM403Flags.on = true;
        Binder.uid = 20010502;
        Binder.pid = 4200;
        Process.myUidVal = 20010502;
        Process.myPidVal = 4200;
        D2OperationPermission.scoped = false;
        GmsM403Runtime.own = new BmsInstallationIdentity("jp.ne.ibis.ibispaintx.app", 20010502);
        GmsM403Runtime.fail = null;
        AndroidPackageResolver.ownDeclared.clear();
        AndroidPackageResolver.ownDeclared.add("jp.ne.ibis.ibispaintx.app.provider.Artwork");

        Uri ownUri = new Uri("content://jp.ne.ibis.ibispaintx.app.provider.Artwork/", "jp.ne.ibis.ibispaintx.app.provider.Artwork");
        p.revokeUriPermission(null, null, ownUri, 3, 0);
        passed++;
        p.revokeUriPermission(null, null, ownUri, 3, 200);
        passed++;
        p.revokeUriPermission(null, null, ownUri, 3, UserHandle.USER_CURRENT);
        passed++;
        p.revokeUriPermission(null, null, ownUri, 3, UserHandle.USER_CURRENT_OR_SELF);
        passed++;
        Uri ownEmb0 = new Uri("content://0@jp.ne.ibis.ibispaintx.app.provider.Artwork/", "0@jp.ne.ibis.ibispaintx.app.provider.Artwork");
        p.revokeUriPermission(null, null, ownEmb0, 3, 200);
        passed++;
        Uri ownEmb200 = new Uri("content://200@jp.ne.ibis.ibispaintx.app.provider.Artwork/", "200@jp.ne.ibis.ibispaintx.app.provider.Artwork");
        p.revokeUriPermission(null, null, ownEmb200, 3, 200);
        passed++;

        // grantUriPermission & checkUriPermission MUST still fail closed even on own authority
        expectSec("grantUriPermission still fails closed on own uri",
                () -> p.grantUriPermission(null, "com.other", ownUri, 1, 200));
        check("checkUriPermission still denies on own uri",
                p.checkUriPermission(ownUri, 4200, 20010502, 1, 200, null) == -1);

        // Foreign / null / empty / bad-scheme / cross-user / bad-embedded / cross-uid / cross-pid / D2-scoped
        expectSec("revoke null uri", () -> p.revokeUriPermission(null, null, null, 3, 200));
        expectSec("revoke empty auth", () -> p.revokeUriPermission(null, null, new Uri("content:///", ""), 3, 200));
        expectSec("revoke foreign auth", () -> p.revokeUriPermission(null, null, new Uri("content://com.other.fp/a", "com.other.fp"), 3, 200));
        expectSec("revoke file scheme", () -> p.revokeUriPermission(null, null, new Uri("file://jp.ne.ibis.ibispaintx.app.provider.Artwork/a", "jp.ne.ibis.ibispaintx.app.provider.Artwork"), 3, 200));
        expectSec("revoke http scheme", () -> p.revokeUriPermission(null, null, new Uri("http://jp.ne.ibis.ibispaintx.app.provider.Artwork/a", "jp.ne.ibis.ibispaintx.app.provider.Artwork"), 3, 200));
        expectSec("revoke cross-user 201", () -> p.revokeUriPermission(null, null, ownUri, 3, 201));
        expectSec("revoke cross-user embedded 201@", () -> p.revokeUriPermission(null, null, new Uri("content://201@jp.ne.ibis.ibispaintx.app.provider.Artwork/", "201@jp.ne.ibis.ibispaintx.app.provider.Artwork"), 3, 200));
        expectSec("revoke bad embedded user abc@", () -> p.revokeUriPermission(null, null, new Uri("content://abc@jp.ne.ibis.ibispaintx.app.provider.Artwork/", "abc@jp.ne.ibis.ibispaintx.app.provider.Artwork"), 3, 200));

        Binder.uid = 20010999;
        expectSec("revoke cross-uid", () -> p.revokeUriPermission(null, null, ownUri, 3, 200));
        Binder.uid = 20010502;

        Binder.pid = 9999;
        expectSec("revoke cross-pid", () -> p.revokeUriPermission(null, null, ownUri, 3, 200));
        Binder.pid = 4200;

        D2OperationPermission.scoped = true;
        expectSec("revoke under D2 operation scope", () -> p.revokeUriPermission(null, null, ownUri, 3, 200));
        D2OperationPermission.scoped = false;

        GmsM403Runtime.own = new BmsInstallationIdentity("jp.ne.ibis.ibispaintx.app", 20010999);
        expectSec("revoke mismatched principal uid", () -> p.revokeUriPermission(null, null, ownUri, 3, 200));
        GmsM403Runtime.own = new BmsInstallationIdentity("jp.ne.ibis.ibispaintx.app", 20010502);
    }

    static void testEmptyMediaStore() throws Exception {
        RegistryMediaProbe reg = new RegistryMediaProbe();
        GmsM403Flags.on = true;
        GmsProviderDirectory.ordinary = true;
        GmsProviderDirectory.resolveMode = 0; // IncompleteProviderCatalogue
        AndroidPackageResolver.currentDeclaresMedia = false;
        AndroidPackageResolver.currentThrow = null;

        // Positive: ordinary app querying "media" with IncompleteProviderCatalogue
        ContentProviderHolder h = reg.acquireProvider("media", true, 200);
        check("media fallback non-null", h != null && h.provider instanceof EmptyMediaStoreProvider);
        check("media fallback info.authority=media", h != null && "media".equals(h.info.authority));
        check("media fallback non-exported", h != null && !h.info.exported);

        EmptyMediaStoreProvider mp = (EmptyMediaStoreProvider) h.provider;
        Uri mediaUri = new Uri("content://media/external/images/media", "media");
        String[] proj = new String[]{"_id", "_display_name", "relative_path", "date_modified"};
        Cursor c = mp.query(null, mediaUri, proj, null, null);
        check("media query non-null cursor", c != null);
        check("media query 0 rows", c != null && c.getCount() == 0);
        check("media query exact projection", c != null && Arrays.equals(c.getColumnNames(), proj));
        Cursor cDef = mp.query(null, new Uri("content://200@media/external/images/media", "200@media"), null, null, null);
        check("media query user-prefixed + default projection", cDef != null && cDef.getCount() == 0 && cDef.getColumnIndex("_id") == 0);

        // Non-media URI rejected
        check("reject null uri", mp.query(null, null, proj, null, null) == null);
        check("reject foreign auth uri", mp.query(null, new Uri("content://contacts/1", "contacts"), proj, null, null) == null);
        check("reject bad user prefix uri", mp.query(null, new Uri("content://abc@media/1", "abc@media"), proj, null, null) == null);

        // All mutators & permissions fail closed
        check("insert null", mp.insert(null, mediaUri, null, null) == null);
        check("bulkInsert 0", mp.bulkInsert(null, mediaUri, null) == 0);
        check("update 0", mp.update(null, mediaUri, null, null) == 0);
        check("delete 0", mp.delete(null, mediaUri, null) == 0);
        check("call null", mp.call(null, "media", "m", null, null) == null);
        check("getType null", mp.getType(null, mediaUri) == null);
        check("checkUriPermission denied", mp.checkUriPermission(null, mediaUri, 20010502, 1) == PackageManager.PERMISSION_DENIED);
        check("refresh false", !mp.refresh(null, mediaUri, null, null));
        try {
            mp.openFile(null, mediaUri, "r", null);
            check("openFile throws FNFE", false);
        } catch (FileNotFoundException ok) {
            passed++;
        }
        try {
            mp.openAssetFile(null, mediaUri, "r", null);
            check("openAssetFile throws FNFE", false);
        } catch (FileNotFoundException ok) {
            passed++;
        }
        try {
            mp.openTypedAssetFile(null, mediaUri, "image/*", null, null);
            check("openTypedAssetFile throws FNFE", false);
        } catch (FileNotFoundException ok) {
            passed++;
        }
        RemoteCallback cb = new RemoteCallback();
        mp.getTypeAsync(null, mediaUri, cb);
        check("getTypeAsync replies", cb.calls == 1);

        // Registry negative gates:
        check("non-media authority returns null", reg.acquireProvider("contacts", true, 200) == null);
        check("settings authority does not use empty media", reg.acquireProvider("settings", true, 200) == null);

        GmsProviderDirectory.ordinary = false;
        check("non-ordinary caller gets null (no empty media)", reg.acquireProvider("media", true, 200) == null);
        GmsProviderDirectory.ordinary = true;

        AndroidPackageResolver.currentDeclaresMedia = true;
        check("self-declared media returns null", reg.acquireProvider("media", true, 200) == null);
        AndroidPackageResolver.currentDeclaresMedia = false;

        AndroidPackageResolver.currentThrow = new IllegalStateException("stale");
        check("current declared throw returns null", reg.acquireProvider("media", true, 200) == null);
        AndroidPackageResolver.currentThrow = null;

        GmsProviderDirectory.resolveMode = 1; // Resolved Android owner
        check("resolved android owner returns null", reg.acquireProvider("media", true, 200) == null);
        GmsProviderDirectory.resolveMode = 2; // Non-catalogue ISE
        check("non-catalogue ISE returns null", reg.acquireProvider("media", true, 200) == null);
        GmsProviderDirectory.resolveMode = 0;

        check("holderForHost(null) returns null", EmptyMediaStoreProvider.holderForHost(null) == null);
    }

    static void testPlatformCompat() throws Exception {
        final boolean[] localVal = {true};
        PlatformCompatLogic logic = new PlatformCompatLogic(new PlatformCompatLogic.Host() {
            @Override public int myUid() { return 20010502; }
            @Override public int myUserId() { return 200; }
            @Override public String ownPackageName() { return "com.adsk.sketchbook"; }
            @Override public boolean isChangeEnabledLocal(long id) { return localVal[0]; }
            @Override public SecurityException systemOnly(String m) { return new SecurityException("sysonly:" + m); }
        });
        check("compat own pkg user 200 true", logic.isChangeEnabledByPackageName(123L, "com.adsk.sketchbook", 200));
        check("compat own pkg user 0 true", logic.isChangeEnabledByPackageName(123L, "com.adsk.sketchbook", 0));
        localVal[0] = false;
        check("compat own pkg false honored", !logic.isChangeEnabledByPackageName(123L, "com.adsk.sketchbook", 200));
        check("compat own uid false honored", !logic.isChangeEnabledByUid(123L, 20010502));
        check("compat own appInfo false honored", !logic.isChangeEnabled(123L, "com.adsk.sketchbook", 0));
        check("compat own uid-only appInfo", !logic.isChangeEnabled(123L, null, 20010502));
        check("compat archive appInfo default true without throwing", logic.isChangeEnabled(123L, "com.archive.apk", 0));
        localVal[0] = true;
        check("compat statsd false", !logic.isLogChangeChecksToStatsd());
        logic.reportChange(123L, "com.adsk.sketchbook", 20010502);
        logic.reportChangeByPackageName(123L, "com.adsk.sketchbook", 200);
        logic.reportChangeByUid(123L, 20010502);
        logic.enforceAppConfigAccess("com.adsk.sketchbook", 20010502);
        passed += 4;

        expectSec("compat cross-user 201", () -> logic.isChangeEnabledByPackageName(123L, "com.adsk.sketchbook", 201));
        expectSec("compat foreign pkg", () -> logic.isChangeEnabledByPackageName(123L, "com.other", 200));
        expectSec("compat foreign uid", () -> logic.isChangeEnabledByUid(123L, 20010999));
        expectSec("compat report foreign", () -> logic.reportChangeByUid(123L, 20010999));
        expectSec("compat mutator denied", () -> logic.rejectPrivilegedMutator("setOverrides"));
        expectIae("compat empty pkg", () -> logic.isChangeEnabledByPackageName(123L, "", 200));
    }

    static void testAutofill() throws Exception {
        AutofillLogic logic = new AutofillLogic(new AutofillLogic.Host() {
            @Override public int myUserId() { return 200; }
            @Override public SecurityException systemOnly(String m) { return new SecurityException("sysonly:" + m); }
        });
        check("autofill addClient disabled 200", logic.addClientFlags(200) == 0);
        check("autofill addClient disabled 0", logic.addClientFlags(0) == 0);
        check("autofill isServiceSupported 0", logic.isServiceSupportedResult(200) == 0);
        check("autofill isServiceEnabled 0", logic.isServiceEnabledResult(200, "com.app") == 0);
        check("autofill startSession NO_SESSION", logic.startSessionResult(200) == AutofillLogic.NO_SESSION);
        check("autofill restoreSession 0", logic.restoreSessionResult() == 0);
        logic.removeClient(200);
        logic.enforceSessionUser(200, "finishSession");
        passed += 2;

        expectSec("autofill addClient cross-user", () -> logic.addClientFlags(201));
        expectSec("autofill isServiceSupported cross-user", () -> logic.isServiceSupportedResult(201));
        expectSec("autofill startSession cross-user", () -> logic.startSessionResult(201));
        expectSec("autofill session cross-user", () -> logic.enforceSessionUser(201, "cancelSession"));
        expectSec("autofill privileged mutator", () -> logic.rejectPrivilegedMutator("autofillRemoteApp"));
        expectIae("autofill empty pkg", () -> logic.isServiceEnabledResult(200, ""));
    }

    static void testVoiceInteraction() throws Exception {
        VoiceInteractionLogic logic = new VoiceInteractionLogic(m -> new SecurityException("sysonly:" + m));
        check("voice assist false", !logic.activeServiceSupportsAssist());
        check("voice keyguard false", !logic.activeServiceSupportsLaunchFromKeyguard());
        check("voice session running false", !logic.isSessionRunning());
        check("voice disabledShowContext 0", logic.getDisabledShowContext() == 0);
        check("voice userDisabledShowContext 0", logic.getUserDisabledShowContext() == 0);
        check("voice a11y detection false", !logic.getAccessibilityDetectionEnabled());
        check("voice keyphrase enrolled false", !logic.isEnrolledForKeyphrase());
        logic.notifyActivityEventChanged(); // Activity lifecycle hook must NEVER throw SecurityException
        passed++;
        expectSec("voice privileged showSession", () -> logic.rejectPrivileged("showSession"));
    }

    static void testLegacyPermission() throws Exception {
        LegacyPermissionLogic logic = new LegacyPermissionLogic(m -> new SecurityException("sysonly:" + m));
        check("legacy deviceId denied", logic.checkDeviceIdentifierAccess("com.app", "msg", null, 1, 20010502) == -1);
        check("legacy phoneNum denied", logic.checkPhoneNumberAccess("com.app", "msg", null, 1, 20010502) == -1);
        expectSec("legacy privileged grant", () -> logic.rejectPrivilegedMutator("grantDefaultPermissionsToEnabledCarrierApps"));
    }
}
"""


def build_and_run(jdk: Path, texts: dict[str, str]) -> tuple[int, str, str]:
    with tempfile.TemporaryDirectory(prefix="r5w-test-") as td:
        d = Path(td)
        for rel, body in STUB_FILES.items():
            p = d / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(body)

        # Write real production logic & EmptyMediaStoreProvider classes
        for rel in (EMPTY_MEDIA, COMPAT, AUTOFILL, VOICE, LEGACY):
            t = texts[rel]
            pkg = re.search(r"^\s*package\s+([\w.]+)\s*;", t, re.M).group(1)
            out = d / pkg.replace(".", "/") / (Path(rel).stem + ".java")
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(t)

        # Extract real ActivityManagerAdapter URI permission methods into RevokeProbe
        ams = texts[AMS]
        revoke_probe = (
            "package adapter.activity;\n"
            "import android.app.IApplicationThread;\n"
            "import android.net.Uri;\n"
            "import android.os.IBinder;\n"
            "import android.os.RemoteException;\n"
            "public class RevokeProbe {\n"
            "    static void logPartial(String a, String b) {}\n"
            "    static void logStub(String a, String b) {}\n"
            + extract_method(ams, "    public int checkUriPermission(") + "\n"
            + extract_method(ams, "    public void grantUriPermission(") + "\n"
            + extract_method(ams, "    public void revokeUriPermission(") + "\n"
            + "}\n"
        )
        rp = d / "adapter/activity/RevokeProbe.java"
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(revoke_probe)

        # Extract real ContentProviderRegistry 3-arg acquireProvider + maybeAcquireEmptyMediaStore
        reg = texts[REG]
        reg_probe = (
            "package adapter.contentprovider;\n"
            "import android.app.ContentProviderHolder;\n"
            "import android.content.pm.ApplicationInfo;\n"
            "import android.content.pm.ProviderInfo;\n"
            "import adapter.core.AdapterLog;\n"
            "import java.util.Map;\n"
            "import java.util.concurrent.ConcurrentHashMap;\n"
            "public class RegistryMediaProbe {\n"
            "    private static final String TAG = \"Probe\";\n"
            "    private final Map<String, ContentProviderHolder> mLocalProviders = new ConcurrentHashMap<>();\n"
            "    private final Map<String, ProviderInfo> mOwnAppProviders = new ConcurrentHashMap<>();\n"
            "    private ContentProviderHolder acquireProvider(String authority, boolean stable, int userId, Object ext, boolean auth) { return null; }\n"
            "    private static ApplicationInfo hostAppInfo() {\n"
            "        ApplicationInfo ai = new ApplicationInfo();\n"
            "        ai.packageName = \"com.adsk.sketchbook\";\n"
            "        ai.processName = \"com.adsk.sketchbook\";\n"
            "        ai.uid = 20010987;\n"
            "        return ai;\n"
            "    }\n"
            + extract_method(reg, "    public ContentProviderHolder acquireProvider(String authority,boolean stable,int userId)") + "\n"
            + extract_method(reg, "    private ContentProviderHolder maybeAcquireEmptyMediaStore()") + "\n"
            + "}\n"
        )
        rgp = d / "adapter/contentprovider/RegistryMediaProbe.java"
        rgp.parent.mkdir(parents=True, exist_ok=True)
        rgp.write_text(reg_probe)

        (d / "R5wTestRunner.java").write_text(HARNESS)
        cls_dir = d / "classes"
        cls_dir.mkdir()
        javas = sorted(str(p) for p in d.rglob("*.java"))
        c = subprocess.run([str(jdk / "javac"), "-d", str(cls_dir), *javas], capture_output=True, text=True)
        if c.returncode != 0:
            return 2, c.stdout, c.stderr
        r = subprocess.run([str(jdk / "java"), "-cp", str(cls_dir), "R5wTestRunner"], capture_output=True, text=True)
        return r.returncode, r.stdout, r.stderr


def main() -> int:
    jdk = hostreq.jdk_bin(__file__)
    orig = {p: (ROOT / p).read_text() for p in (AMS, REG, EMPTY_MEDIA, COMPAT, AUTOFILL, VOICE, LEGACY)}

    rc, out, err = build_and_run(jdk, orig)
    print(out.strip())
    if err.strip():
        print(err.strip(), file=sys.stderr)
    if rc != 0:
        print(f"BASELINE FAILED rc={rc}")
        return 1

    if "--selftest-mutations" in sys.argv:
        killed = 0
        for name, path, before, after in MUTANTS:
            if orig[path].count(before) != 1:
                print(f"MUTANT BAD ANCHOR: {name} (count={orig[path].count(before)})")
                return 1
            mutated = dict(orig)
            mutated[path] = orig[path].replace(before, after, 1)
            mrc, mout, merr = build_and_run(jdk, mutated)
            if mrc == 1:
                killed += 1
                print(f"MUTATION KILLED   {name}")
            else:
                print(f"MUTATION SURVIVED/ERR ({mrc}) {name}\n  stdout={mout.strip()}\n  stderr={merr.strip()}")
                return 1
        print(f"mutations: {killed}/{len(MUTANTS)} killed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
