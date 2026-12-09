#!/usr/bin/env python3
"""Compile the production DomainVerificationManager adapter against the pinned AOSP 17 AIDL and run its
ordinary-caller table.

The adapter is compiled as is.  AOSP's own IntentFilter.handlesWebUris body and android.util.Patterns are
compiled from the AOSP tree, so the web-domain collection runs on real AOSP logic; the remaining android types
are small fixtures.  Constants and every denial text are read from (or pinned against) the AOSP sources.
Run: python3 tool/tests/host_domain_verification_test.py [--selftest-mutations]
"""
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
ADAPTER = BRIDGE / 'domain-verification/java/DomainVerificationManagerAdapter.java'
ROUTE = BRIDGE / 'core/java/OHServiceManager.java'
CORE = 'frameworks/base/core/java/android/'
SERVICE = 'frameworks/base/services/core/java/com/android/server/pm/verify/domain/'
AIDL = CORE + 'content/pm/verify/domain/IDomainVerificationManager.aidl'

# (AOSP file, text that must still be there): the behaviour the adapter and the harness reproduce.
AOSP_PINS = [
    (SERVICE + 'DomainVerificationManagerStub.java',
     'return new ServiceSpecificException(\n                    DomainVerificationManager.INTERNAL_ERROR_NAME_NOT_FOUND);'),
    (SERVICE + 'DomainVerificationService.java', 'mEnforcer.assertApprovedUserStateQuerent(mConnection.getCallingUid(),'),
    (SERVICE + 'DomainVerificationService.java', 'domainState = DomainVerificationUserState.DOMAIN_STATE_NONE;'),
    (SERVICE + 'DomainVerificationService.java', 'userState == null || userState.isLinkHandlingAllowed();'),
    (SERVICE + 'DomainVerificationService.java', 'ArraySet<String> webDomains = mCollector.collectAllWebDomains(pkg);'),
    (SERVICE + 'DomainVerificationService.java', '"Caller is not allowed to set state code " + state);'),
    (SERVICE + 'DomainVerificationService.java', 'mEnforcer.assertApprovedVerifier(mConnection.getCallingUid(), mProxy);'),
    (SERVICE + 'DomainVerificationService.java', 'mEnforcer.assertApprovedQuerent(mConnection.getCallingUid(), mProxy);'),
    (SERVICE + 'DomainVerificationService.java', 'android.Manifest.permission.DOMAIN_VERIFICATION_AGENT,\n'
     '                "Caller " + mConnection.getCallingUid() + " does not hold "'),
    (SERVICE + 'DomainVerificationService.java', 'public Bundle getUriRelativeFilterGroups(@NonNull String packageName,\n'
     '            @NonNull List<String> domains) {\n        Bundle bundle = new Bundle();'),
    (SERVICE + 'DomainVerificationCollector.java', 'return collectDomains(pkg, false /* checkAutoVerify */, true /* valid */);'),
    (SERVICE + 'DomainVerificationCollector.java', 'if (!intentFilter.hasCategory(Intent.CATEGORY_DEFAULT)\n'
     '                        || !intentFilter.handlesWebUris(checkAutoVerify)) {'),
    (SERVICE + 'DomainVerificationCollector.java', 'Pattern.compile("(\\\\*\\\\.)?" + Patterns.DOMAIN_NAME.pattern());'),
    (SERVICE + 'DomainVerificationCollector.java', 'MAX_DOMAINS_BYTE_SIZE = 1024 * 1024;'),
    (SERVICE + 'DomainVerificationEnforcer.java', '"Caller is not allowed to edit other users");'),
    (SERVICE + 'DomainVerificationEnforcer.java', '"Caller is not allowed to edit user selections");'),
    (SERVICE + 'DomainVerificationEnforcer.java', '"Caller is not allowed to query other users");'),
    (SERVICE + 'DomainVerificationEnforcer.java', '"Caller is not allowed to query user selections");'),
    (SERVICE + 'DomainVerificationEnforcer.java', '" is not allowed to query domain verification state");'),
    (SERVICE + 'DomainVerificationEnforcer.java', '+ " does not have any of the following permission:"\n'
     '                                     + " QUERY_DOMAIN_VERIFICATION, DUMP");'),
    (SERVICE + 'DomainVerificationEnforcer.java', '+ "UPDATE_DOMAIN_VERIFICATION_USER_SELECTION, QUERY_DOMAIN_VERIFICATION.");'),
    (SERVICE + 'DomainVerificationEnforcer.java', '+ " is not the approved domain verification agent");'),
    (SERVICE + 'DomainVerificationEnforcer.java', 'throw new SecurityException("User " + targetUserId + " does not exist");'),
    (SERVICE + 'DomainVerificationEnforcer.java', '            case Process.ROOT_UID:\n            case Process.SHELL_UID:\n'
     '            case Process.SYSTEM_UID:\n                isAllowed = true;'),
    (SERVICE + 'DomainVerificationManagerStub.java', 'return mService.setDomainVerificationStatus(UUID.fromString(domainSetId),\n'
     '                    domainSet.getDomains(), state);'),
    (SERVICE + 'DomainVerificationManagerStub.java', 'return mService.setDomainVerificationUserSelection(UUID.fromString(domainSetId),\n'
     '                    domainSet.getDomains(), enabled, userId);'),
    (SERVICE + 'DomainVerificationService.java', '                        + android.Manifest.permission.DOMAIN_VERIFICATION_AGENT);\n'
     '        if (bundle.isEmpty()) {\n            return;'),
    (CORE + 'app/ActivityManager.java', '        // Root, system server get to do everything.\n'
     '        if (canAccessUnexportedComponents(uid)) {\n            return PackageManager.PERMISSION_GRANTED;'),
    (CORE + 'app/ActivityManager.java', 'return (appId == Process.ROOT_UID || appId == Process.SYSTEM_UID);'),
    (CORE + 'app/ContextImpl.java', '"Neither user " + uid + " nor current process has "'),
    (CORE + 'app/ContextImpl.java', '"uid " + uid + " does not have ") +'),
    (CORE + 'content/pm/verify/domain/DomainVerificationUtils.java', 'return string.length() * 2 + 12;'),
]

# name -> (AOSP file, regex) for the integer constants the harness compares with.
CONSTANTS = {
    'NONE': (CORE + 'content/pm/verify/domain/DomainVerificationUserState.java', r'DOMAIN_STATE_NONE = (\d+);'),
    'SELECTED': (CORE + 'content/pm/verify/domain/DomainVerificationUserState.java', r'DOMAIN_STATE_SELECTED = (\d+);'),
    'VERIFIED': (CORE + 'content/pm/verify/domain/DomainVerificationUserState.java', r'DOMAIN_STATE_VERIFIED = (\d+);'),
    'SUCCESS': (CORE + 'content/pm/verify/domain/DomainVerificationState.java', r'int STATE_SUCCESS = (\d+);'),
    'FIRST_VERIFIER': (CORE + 'content/pm/verify/domain/DomainVerificationState.java',
                       r'int STATE_FIRST_VERIFIER_DEFINED = (0b[01]+|\d+);'),
    'NAME_NOT_FOUND': (CORE + 'content/pm/verify/domain/DomainVerificationManager.java',
                       r'INTERNAL_ERROR_NAME_NOT_FOUND = (\d+);'),
    'SET_ID_INVALID': (CORE + 'content/pm/verify/domain/DomainVerificationManager.java',
                       r'ERROR_DOMAIN_SET_ID_INVALID = (\d+);'),
}


def types(c, handles_web_uris):
    return {
        'android.Manifest': '''class Manifest { public static final class permission {
            public static final String DOMAIN_VERIFICATION_AGENT = "android.permission.DOMAIN_VERIFICATION_AGENT",
                INTENT_FILTER_VERIFICATION_AGENT = "android.permission.INTENT_FILTER_VERIFICATION_AGENT",
                QUERY_ALL_PACKAGES = "android.permission.QUERY_ALL_PACKAGES",
                INTERACT_ACROSS_USERS = "android.permission.INTERACT_ACROSS_USERS",
                UPDATE_DOMAIN_VERIFICATION_USER_SELECTION = "android.permission.UPDATE_DOMAIN_VERIFICATION_USER_SELECTION",
                QUERY_DOMAIN_VERIFICATION = "android.permission.QUERY_DOMAIN_VERIFICATION",
                DUMP = "android.permission.DUMP";
        } }''',
        'android.app.ActivityThread': 'class ActivityThread { public static String packageName; '
                                     'public static String currentPackageName() { return packageName; } }',
        'android.content.Intent': '''class Intent { public static final String ACTION_VIEW = "android.intent.action.VIEW",
            CATEGORY_BROWSABLE = "android.intent.category.BROWSABLE", CATEGORY_DEFAULT = "android.intent.category.DEFAULT"; }''',
        'android.content.UriRelativeFilterGroup': 'class UriRelativeFilterGroup {}',
        'android.content.IntentFilter': '''class IntentFilter {
            public static final String SCHEME_HTTP = "http", SCHEME_HTTPS = "https";
            private final java.util.List<String> mActions = new java.util.ArrayList<>(), mCategories = new java.util.ArrayList<>();
            private java.util.ArrayList<String> mDataSchemes;
            private final java.util.List<AuthorityEntry> mAuthorities = new java.util.ArrayList<>();
            public static final class AuthorityEntry {
                private final String mHost;
                AuthorityEntry(String host) { mHost = host; }
                public String getHost() { return mHost; }
            }
            public IntentFilter action(String a) { mActions.add(a); return this; }
            public IntentFilter category(String c) { mCategories.add(c); return this; }
            public IntentFilter scheme(String s) { if (mDataSchemes == null) mDataSchemes = new java.util.ArrayList<>(); mDataSchemes.add(s); return this; }
            public IntentFilter host(String h) { mAuthorities.add(new AuthorityEntry(h)); return this; }
            public final boolean hasAction(String a) { return mActions.contains(a); }
            public final boolean hasCategory(String c) { return mCategories.contains(c); }
            public final int countDataAuthorities() { return mAuthorities.size(); }
            public final AuthorityEntry getDataAuthority(int i) { return mAuthorities.get(i); }
            // AOSP 17 IntentFilter.handlesWebUris, compiled from the AOSP source:
            %s
        }''' % handles_web_uris,
        'android.content.pm.PackageManager': 'class PackageManager { public static final int PERMISSION_GRANTED = 0, PERMISSION_DENIED = -1; }',
        'android.content.pm.PermissionInfo': '''class PermissionInfo { public static final int PROTECTION_NORMAL = 0,
            PROTECTION_SIGNATURE = 2, PROTECTION_MASK_BASE = 0xf; }''',
        'android.content.pm.PackageParser': '''class PackageParser {
            public static class ActivityIntentInfo extends android.content.IntentFilter {}
            public static class Activity { public final java.util.ArrayList<ActivityIntentInfo> intents = new java.util.ArrayList<>(); }
            public static class Package { public final java.util.ArrayList<Activity> activities = new java.util.ArrayList<>(); }
        }''',
        'android.content.pm.verify.domain.DomainOwner': 'class DomainOwner {}',
        'android.content.pm.verify.domain.DomainSet': '''class DomainSet { private final java.util.Set<String> mDomains;
            public DomainSet(java.util.Set<String> domains) { mDomains = domains; }
            public java.util.Set<String> getDomains() { return mDomains; } }''',
        'android.content.pm.verify.domain.DomainVerificationInfo': 'class DomainVerificationInfo {}',
        'android.content.pm.verify.domain.DomainVerificationManager': 'class DomainVerificationManager { '
            'public static final int INTERNAL_ERROR_NAME_NOT_FOUND = %(NAME_NOT_FOUND)s, '
            'ERROR_DOMAIN_SET_ID_INVALID = %(SET_ID_INVALID)s; }' % c,
        'android.content.pm.verify.domain.DomainVerificationState': 'interface DomainVerificationState { '
            'int STATE_SUCCESS = %(SUCCESS)s; int STATE_FIRST_VERIFIER_DEFINED = %(FIRST_VERIFIER)s; }' % c,
        'android.content.pm.verify.domain.DomainVerificationUserState': '''class DomainVerificationUserState {
            public static final int DOMAIN_STATE_NONE = %(NONE)s, DOMAIN_STATE_SELECTED = %(SELECTED)s,
                DOMAIN_STATE_VERIFIED = %(VERIFIED)s;
            public final java.util.UUID id; public final String packageName; public final android.os.UserHandle user;
            public final boolean linkHandlingAllowed; public final java.util.Map<String, Integer> hosts;
            public DomainVerificationUserState(java.util.UUID id, String packageName, android.os.UserHandle user,
                    boolean linkHandlingAllowed, java.util.Map<String, Integer> hosts) {
                this.id = id; this.packageName = packageName; this.user = user;
                this.linkHandlingAllowed = linkHandlingAllowed; this.hosts = hosts;
            }
        }''' % c,
        'android.content.pm.verify.domain.DomainVerificationUtils': '''class DomainVerificationUtils {
            public static int estimatedByteSizeOf(String string) { return string.length() * 2 + 12; } }''',
        'android.os.Binder': 'class Binder { public static int uid = 20010000; public static int getCallingUid() { return uid; } }',
        'android.os.Bundle': 'class Bundle extends java.util.HashMap<String, Object> {}',
        'android.os.Process': '''class Process { public static final int ROOT_UID = 0, SYSTEM_UID = 1000, SHELL_UID = 2000;
            public static int myUid() { return 20010000; } }''',
        'android.os.ServiceSpecificException': '''class ServiceSpecificException extends RuntimeException {
            public final int errorCode; public ServiceSpecificException(int code) { errorCode = code; } }''',
        'android.os.UserHandle': '''class UserHandle { public final int id; private UserHandle(int id) { this.id = id; }
            public static int myUserId() { return 200; } public static UserHandle of(int id) { return new UserHandle(id); } }''',
        'android.text.TextUtils': 'class TextUtils { public static boolean isEmpty(CharSequence s) { return s == null || s.length() == 0; } }',
        'android.util.ArraySet': '''class ArraySet<E> extends java.util.LinkedHashSet<E> {
            public E valueAt(int i) { return new java.util.ArrayList<>(this).get(i); } }''',
        'android.util.ArrayMap': 'class ArrayMap<K, V> extends java.util.LinkedHashMap<K, V> { public ArrayMap(int n) { super(n); } }',
        # adapter.core.BootFlags (tested in host_boot_flags_test.py) caches its answer; this stand-in lets a case flip it.
        'adapter.core.BootFlags': 'class BootFlags { public static boolean redact = true; '
                                  'public static boolean redactWebOtpSmsApi() { return redact; } }',
        'adapter.appops.AppOpsManagerAdapter': '''class AppOpsManagerAdapter { public static java.util.Set<String> granted = new java.util.HashSet<>();
            public static int verifyOhPermission(int uid, String pkg, String permission) { return granted.contains(permission) ? 0 : -1; } }''',
        'adapter.packagemanager.PermissionMapper': '''class PermissionMapper { public static java.util.Map<String, String> map = new java.util.HashMap<>();
            public static String[] mapToOHAll(String p) { String o = map.get(p);
                return new String[] { o != null ? o : "ohos.permission.android." + p.substring(p.lastIndexOf('.') + 1) }; }
            public static boolean isPseudo(String p) { return p.startsWith("pseudo.") || p.startsWith("ohos.permission.android."); } }''',
        'adapter.packagemanager.AndroidPackageResolver': '''class AndroidPackageResolver {
            public static android.content.pm.PackageParser.Package parsed; public static java.util.Map<String, Integer> levels = new java.util.HashMap<>();
            public static String locateApk(String pkg) { return "/data/app/" + pkg + "/base.apk"; }
            public static android.content.pm.PackageParser.Package parseApk(String path) {
                if (!("/data/app/" + android.app.ActivityThread.currentPackageName() + "/base.apk").equals(path)) throw new AssertionError("parsed another APK: " + path);
                return parsed; }
            public static java.util.Map<String, Integer> frameworkPermissionLevels() { return levels; } }''',
        'adapter.packagemanager.PackageManagerAdapter': '''class PackageManagerAdapter { public static java.util.Set<String> normal = new java.util.HashSet<>();
            public static PackageManagerAdapter getInstance() { return new PackageManagerAdapter(); }
            public int checkPermission(String perm, String pkg, int user) {
                if (!pkg.equals(android.app.ActivityThread.currentPackageName()) || user != 200) throw new AssertionError("wrong grant query");
                return normal.contains(perm) ? 0 : -1; } }''',
        'adapter.core.AdapterLog': with_routed('''class AdapterLog { public static String last;
            public static void partial(String tag, String msg) { last = "PARTIAL " + msg; }
            public static void deferred(String tag, String msg) { last = "DEFERRED " + msg; } }'''),
    }


HARNESS = r'''
import adapter.appops.AppOpsManagerAdapter;
import adapter.core.AdapterLog;
import adapter.domainverification.DomainVerificationManagerAdapter;
import adapter.packagemanager.AndroidPackageResolver;
import adapter.packagemanager.PackageManagerAdapter;
import adapter.packagemanager.PermissionMapper;
import android.app.ActivityThread;
import android.content.IntentFilter;
import android.content.pm.PackageParser;
import android.content.pm.verify.domain.DomainVerificationUserState;
import android.content.pm.verify.domain.IDomainVerificationManager;
import android.os.Binder;
import android.os.ServiceSpecificException;

public class Main {
    static int passed;
    static final String OWN = "com.ringapp";
    static final String U = "20010000";

    static void check(boolean good, String name) {
        if (!good) throw new AssertionError(name);
        passed++;
    }

    static void rejects(Class<? extends RuntimeException> type, String message, Runnable call) {
        RuntimeException failure = null;
        try {
            call.run();
        } catch (RuntimeException e) {
            failure = e;
        }
        check(failure != null && failure.getClass() == type
                && (message == null || message.equals(failure.getMessage())),
                "expected " + type.getSimpleName() + " <" + message + ">, got " + failure);
    }

    static void unavailable(Runnable call) {
        try {
            call.run();
        } catch (ServiceSpecificException e) {
            check(e.errorCode == android.content.pm.verify.domain.DomainVerificationManager.INTERNAL_ERROR_NAME_NOT_FOUND,
                    "INTERNAL_ERROR_NAME_NOT_FOUND");
            return;
        }
        throw new AssertionError("expected the package-unavailable ServiceSpecificException");
    }

    static PackageParser.Activity activity(IntentFilter... filters) {
        PackageParser.Activity a = new PackageParser.Activity();
        for (IntentFilter f : filters) a.intents.add((PackageParser.ActivityIntentInfo) f);
        return a;
    }

    static PackageParser.ActivityIntentInfo filter() {
        return new PackageParser.ActivityIntentInfo();
    }

    static PackageParser.ActivityIntentInfo web(String... schemes) {
        PackageParser.ActivityIntentInfo f = filter();
        f.action("android.intent.action.VIEW").category("android.intent.category.BROWSABLE")
                .category("android.intent.category.DEFAULT");
        for (String s : schemes) f.scheme(s);
        return f;
    }

    public static void main(String[] args) {
        ActivityThread.packageName = OWN;
        IDomainVerificationManager service = DomainVerificationManagerAdapter.getInstance();
        check(service == DomainVerificationManagerAdapter.getInstance(), "Binder singleton");

        PackageParser.Package pkg = new PackageParser.Package();
        pkg.activities.add(activity(web("https").host("ring.com").host("*.ring.com").host("bad host!").host("")));
        PackageParser.ActivityIntentInfo noDefault = filter();
        noDefault.action("android.intent.action.VIEW").category("android.intent.category.BROWSABLE")
                .scheme("https").host("nodefault.example");
        pkg.activities.add(activity(noDefault, web("ring").host("custom.example")));
        pkg.activities.add(activity(web("ring", "http").host("mixed.example")));
        PackageParser.ActivityIntentInfo noView = filter();
        noView.category("android.intent.category.BROWSABLE").category("android.intent.category.DEFAULT")
                .scheme("https").host("noview.example");
        pkg.activities.add(activity(noView));
        AndroidPackageResolver.parsed = pkg;

        // Own package, own user: AOSP's collected web hosts, every one DOMAIN_STATE_NONE.
        DomainVerificationUserState state = service.getDomainVerificationUserState(OWN, 200);
        check(state != null, "own package has a state");
        check(state.packageName.equals(OWN) && state.user.id == 200, "package and user");
        check(state.linkHandlingAllowed, "no user state: link handling allowed");
        check(state.hosts.equals(java.util.Map.of("ring.com", DomainVerificationUserState.DOMAIN_STATE_NONE,
                "*.ring.com", DomainVerificationUserState.DOMAIN_STATE_NONE,
                "mixed.example", DomainVerificationUserState.DOMAIN_STATE_NONE)), "web hosts: " + state.hosts);
        check(state.id.equals(java.util.UUID.nameUUIDFromBytes(("domain_verification:" + OWN + ":200")
                .getBytes(java.nio.charset.StandardCharsets.UTF_8))), "deterministic id");
        check(state.id.equals(service.getDomainVerificationUserState(OWN, 200).id), "same id for the same install");
        check(AdapterLog.routedLines.equals(java.util.List.of(
                "domain_verification.getDomainVerificationUserState[DEFAULT] result=map(3) branch=PARSED_MANIFEST owner=BOUND_PACKAGE")),
                "gate line: " + AdapterLog.routedLines);

        // Rejected callers: no line, and the first sample stays unclaimed.
        AdapterLog.routedReset();
        unavailable(() -> service.getDomainVerificationUserState("com.other", 200));
        unavailable(() -> service.getDomainVerificationUserState(null, 200));
        rejects(SecurityException.class, "Caller is not allowed to edit other users: uid " + U
                + " does not have android.permission.INTERACT_ACROSS_USERS.",
                () -> service.getDomainVerificationUserState(OWN, 100));
        check(AdapterLog.routedLines.isEmpty(), "rejected callers write no line: " + AdapterLog.routedLines);
        PermissionMapper.map.put("android.permission.INTERACT_ACROSS_USERS", "ohos.permission.INTERACT_ACROSS_LOCAL_ACCOUNTS");
        AppOpsManagerAdapter.granted.add("ohos.permission.INTERACT_ACROSS_LOCAL_ACCOUNTS");
        rejects(SecurityException.class, "User 100 does not exist", () -> service.getDomainVerificationUserState(OWN, 100));
        AppOpsManagerAdapter.granted.clear();

        // No parsed manifest: an empty host map, never invented hosts.
        AndroidPackageResolver.parsed = null;
        DomainVerificationUserState empty = service.getDomainVerificationUserState(OWN, 200);
        check(empty != null && empty.hosts.isEmpty() && empty.linkHandlingAllowed, "no parsed package: empty hosts");
        check(AdapterLog.routedLines.equals(java.util.List.of(
                "domain_verification.getDomainVerificationUserState[DEFAULT] result=map(0) branch=NO_PARSED_PACKAGE owner=BOUND_PACKAGE")),
                "a rejected caller does not consume the first sample: " + AdapterLog.routedLines);
        check(AdapterLog.last.startsWith("PARTIAL "), "[PARTIAL] for a missing parse");
        AndroidPackageResolver.parsed = pkg;

        // The verifier and selection methods: AOSP's denials for an ordinary app.
        String agent = "Caller " + U + " does not hold android.permission.DOMAIN_VERIFICATION_AGENT";
        rejects(SecurityException.class, agent, service::queryValidVerificationPackageNames);
        adapter.core.BootFlags.redact = true;
        rejects(SecurityException.class, "Caller " + U + " does not have any of the following permission:"
                + " QUERY_DOMAIN_VERIFICATION, DUMP", () -> service.getDomainVerificationInfo(OWN));
        adapter.core.BootFlags.redact = false;
        rejects(SecurityException.class, "Caller " + U + " is not allowed to query domain verification state: uid "
                + U + " does not have android.permission.DUMP.", () -> service.getDomainVerificationInfo(OWN));
        rejects(NullPointerException.class, null, () -> service.getOwnersForDomain(null, 200, false));
        rejects(SecurityException.class, "Caller is not allowed to query other users: uid " + U
                + " does not have android.permission.INTERACT_ACROSS_USERS.",
                () -> service.getOwnersForDomain("ring.com", 100, false));
        String queryAll = "Caller " + U + " does not hold android.permission.QUERY_ALL_PACKAGES: uid " + U
                + " does not have android.permission.QUERY_ALL_PACKAGES.";
        rejects(SecurityException.class, queryAll, () -> service.getOwnersForDomain("ring.com", 200, false));
        AndroidPackageResolver.levels.put("android.permission.QUERY_ALL_PACKAGES", 0);
        PackageManagerAdapter.normal.add("android.permission.QUERY_ALL_PACKAGES");
        rejects(SecurityException.class, "Caller is not allowed to query user selections: uid " + U
                + " does not have android.permission.UPDATE_DOMAIN_VERIFICATION_USER_SELECTION.",
                () -> service.getOwnersForDomain("ring.com", 200, true));
        adapter.core.BootFlags.redact = true;
        rejects(SecurityException.class, "Caller " + U + " does not have any of the following permission: "
                + "UPDATE_DOMAIN_VERIFICATION_USER_SELECTION, QUERY_DOMAIN_VERIFICATION.",
                () -> service.getOwnersForDomain("ring.com", 200, true));
        // A requested normal permission is granted; a signature one with no OH mapping never is.
        AndroidPackageResolver.levels.put("android.permission.DOMAIN_VERIFICATION_AGENT", 2);
        PackageManagerAdapter.normal.add("android.permission.DOMAIN_VERIFICATION_AGENT");
        rejects(SecurityException.class, agent, service::queryValidVerificationPackageNames);
        PermissionMapper.map.put("android.permission.DOMAIN_VERIFICATION_AGENT", "pseudo.agent");
        AppOpsManagerAdapter.granted.add("pseudo.agent");
        rejects(SecurityException.class, agent, service::queryValidVerificationPackageNames);

        String setId = java.util.UUID.randomUUID().toString();
        android.content.pm.verify.domain.DomainSet hosts = new android.content.pm.verify.domain.DomainSet(java.util.Set.of("ring.com"));
        rejects(IllegalArgumentException.class, null, () -> service.setDomainVerificationStatus("not-a-uuid", hosts, 1));
        rejects(NullPointerException.class, null, () -> service.setDomainVerificationStatus(setId, null, 1));
        rejects(IllegalArgumentException.class, "Caller is not allowed to set state code 0",
                () -> service.setDomainVerificationStatus(setId, hosts, 0));
        rejects(SecurityException.class, agent, () -> service.setDomainVerificationStatus(setId, hosts, 1));
        rejects(SecurityException.class, agent, () -> service.setDomainVerificationStatus(setId, hosts, 1024));
        String selector = "Caller is not allowed to edit user selections: uid " + U
                + " does not have android.permission.UPDATE_DOMAIN_VERIFICATION_USER_SELECTION.";
        rejects(SecurityException.class, selector, () -> service.setDomainVerificationLinkHandlingAllowed(OWN, false, 200));
        rejects(SecurityException.class, "Caller is not allowed to edit other users: uid " + U
                + " does not have android.permission.INTERACT_ACROSS_USERS.",
                () -> service.setDomainVerificationLinkHandlingAllowed(OWN, false, 100));
        rejects(IllegalArgumentException.class, null, () -> service.setDomainVerificationUserSelection("x", hosts, true, 200));
        rejects(NullPointerException.class, null, () -> service.setDomainVerificationUserSelection(setId, null, true, 200));
        rejects(SecurityException.class, selector, () -> service.setDomainVerificationUserSelection(setId, hosts, true, 200));
        rejects(SecurityException.class, "Caller " + U + " does not hold android.permission.DOMAIN_VERIFICATION_AGENT:"
                + " Neither user " + U + " nor current process has android.permission.DOMAIN_VERIFICATION_AGENT.",
                () -> service.setUriRelativeFilterGroups(OWN, new android.os.Bundle()));
        try {
            android.os.Bundle groups = service.getUriRelativeFilterGroups(OWN, java.util.List.of("ring.com"));
            check(groups != null && groups.isEmpty(), "no verifier-set URI groups");
            check(service.getUriRelativeFilterGroups("com.other", java.util.List.of()).isEmpty(), "other package: empty");
        } catch (RuntimeException e) {
            throw new AssertionError("AOSP enforces nothing on getUriRelativeFilterGroups", e);
        }

        // ROOT and SYSTEM pass AOSP's uid gates and hold every permission (checkComponentPermission);
        // past them this product keeps no state: [DEFERRED].
        String store = " requires an Android domain verification state store";
        for (int privileged : new int[] {0, 1000}) {
            Binder.uid = privileged;
            AdapterLog.last = null;
            rejects(SecurityException.class, "getDomainVerificationInfo" + store, () -> service.getDomainVerificationInfo(OWN));
            check(AdapterLog.last != null && AdapterLog.last.startsWith("DEFERRED "), "deferred WARN for uid " + privileged);
            rejects(SecurityException.class, "queryValidVerificationPackageNames" + store,
                    service::queryValidVerificationPackageNames);
            rejects(IllegalArgumentException.class, "Caller is not allowed to set state code 0",
                    () -> service.setDomainVerificationStatus(setId, hosts, 0));
            rejects(SecurityException.class, "setDomainVerificationStatus" + store,
                    () -> service.setDomainVerificationStatus(setId, hosts, 1));
            rejects(SecurityException.class, "User 100 does not exist",
                    () -> service.setDomainVerificationLinkHandlingAllowed(OWN, false, 100));
            rejects(SecurityException.class, "setDomainVerificationLinkHandlingAllowed" + store,
                    () -> service.setDomainVerificationLinkHandlingAllowed(OWN, false, 200));
            rejects(SecurityException.class, "User 100 does not exist",
                    () -> service.setDomainVerificationUserSelection(setId, hosts, true, 100));
            rejects(SecurityException.class, "setDomainVerificationUserSelection" + store,
                    () -> service.setDomainVerificationUserSelection(setId, hosts, true, 200));
            rejects(SecurityException.class, "User 100 does not exist", () -> service.getOwnersForDomain("ring.com", 100, true));
            rejects(SecurityException.class, "getOwnersForDomain" + store, () -> service.getOwnersForDomain("ring.com", 200, true));
            try {
                service.setUriRelativeFilterGroups(OWN, new android.os.Bundle());
            } catch (RuntimeException e) {
                throw new AssertionError("an empty URI group bundle returns before any state", e);
            }
            android.os.Bundle one = new android.os.Bundle();
            one.put("ring.com", new java.util.ArrayList<>());
            rejects(SecurityException.class, "setUriRelativeFilterGroups" + store, () -> service.setUriRelativeFilterGroups(OWN, one));
        }

        // SHELL passes only the verifier and querent uid gates; elsewhere it holds what com.android.shell requests
        // (DOMAIN_VERIFICATION_AGENT, QUERY_ALL_PACKAGES, INTERACT_ACROSS_USERS, DUMP), not the selection permissions.
        Binder.uid = 2000;
        rejects(SecurityException.class, "getDomainVerificationInfo" + store, () -> service.getDomainVerificationInfo(OWN));
        rejects(SecurityException.class, "queryValidVerificationPackageNames" + store, service::queryValidVerificationPackageNames);
        rejects(SecurityException.class, "setDomainVerificationStatus" + store,
                () -> service.setDomainVerificationStatus(setId, hosts, 1));
        String shellSelector = "Caller is not allowed to edit user selections: uid 2000 does not have"
                + " android.permission.UPDATE_DOMAIN_VERIFICATION_USER_SELECTION.";
        rejects(SecurityException.class, shellSelector, () -> service.setDomainVerificationLinkHandlingAllowed(OWN, false, 200));
        rejects(SecurityException.class, shellSelector, () -> service.setDomainVerificationLinkHandlingAllowed(OWN, false, 100));
        rejects(SecurityException.class, shellSelector, () -> service.setDomainVerificationUserSelection(setId, hosts, true, 200));
        adapter.core.BootFlags.redact = true;
        rejects(SecurityException.class, "Caller 2000 does not have any of the following permission: "
                + "UPDATE_DOMAIN_VERIFICATION_USER_SELECTION, QUERY_DOMAIN_VERIFICATION.",
                () -> service.getOwnersForDomain("ring.com", 200, true));
        adapter.core.BootFlags.redact = false;
        rejects(SecurityException.class, "Caller is not allowed to query user selections: uid 2000 does not have"
                + " android.permission.UPDATE_DOMAIN_VERIFICATION_USER_SELECTION.",
                () -> service.getOwnersForDomain("ring.com", 200, true));
        adapter.core.BootFlags.redact = true;
        rejects(SecurityException.class, "User 100 does not exist", () -> service.getDomainVerificationUserState(OWN, 100));
        try {
            service.setUriRelativeFilterGroups(OWN, new android.os.Bundle());
        } catch (RuntimeException e) {
            throw new AssertionError("shell holds DOMAIN_VERIFICATION_AGENT: an empty bundle returns", e);
        }
        Binder.uid = 20010000;
        System.out.println("passed=" + passed + " failed=0");
    }
}
'''

MUTATIONS = [
    ('answer another package', 'if (packageName == null || !packageName.equals(own)) {', 'if (packageName == null) {'),
    ('drop the cross-user check', '        if (callingUserId != userId) {\n            enforcePermission(',
     '        if (false) {\n            enforcePermission('),
    ('claim hosts verified', 'domains.put(webDomains.valueAt(i), DomainVerificationUserState.DOMAIN_STATE_NONE);',
     'domains.put(webDomains.valueAt(i), DomainVerificationUserState.DOMAIN_STATE_VERIFIED);'),
    ('null own state', '        return state;\n', '        return null;\n'),
    ('random set id', 'return UUID.nameUUIDFromBytes(("domain_verification:" + packageName + ":" + userId)\n'
     '                .getBytes(StandardCharsets.UTF_8));', 'return UUID.randomUUID();'),
    ('link handling disallowed', 'true /* no user state: link handling allowed */', 'false'),
    ('ignore CATEGORY_DEFAULT', '!intentFilter.hasCategory(Intent.CATEGORY_DEFAULT)\n                        || ', ''),
    ('invent hosts on a missing parse', 'webDomains = new ArraySet<>();', 'webDomains = new ArraySet<>(); webDomains.add("example.com");'),
    ('keep invalid hosts', 'if (isValidHost(host)) {', 'if (host != null) {'),
    ('ignore the redact flag', 'if (BootFlags.redactWebOtpSmsApi()) {\n                if (!hasPermission(Manifest.permission.QUERY_DOMAIN_VERIFICATION)',
     'if (true) {\n                if (!hasPermission(Manifest.permission.QUERY_DOMAIN_VERIFICATION)'),
    ('pseudo mapping granted', 'if (PermissionMapper.isPseudo(oh)\n                    || ', 'if ('),
    ('normal level ignored', '== PermissionInfo.PROTECTION_NORMAL) {', '== -1) {'),
    ('selection without the permission', 'enforcePermission(Manifest.permission.UPDATE_DOMAIN_VERIFICATION_USER_SELECTION,\n'
     '                "Caller is not allowed to edit user selections");', ''),
    ('state code checked after the caller', '        domains.getDomains();\n        // DomainVerificationService.setDomainVerificationStatus checks the state before the caller.\n        if (state',
     '        domains.getDomains();\n        assertApprovedVerifier();\n        if (state'),
    ('privileged uids denied as non-verifiers', '        if (isPrivileged(uid)) {\n            return;\n        }\n        boolean legacyAgent', '        boolean legacyAgent'),
    ('selector skips the user existence check', 'assertUsersExist(callingUserId, targetUserId);\n    }\n\n    /** The doesUserExist', '    }\n\n    /** The doesUserExist'),
    ('shell not privileged', 'uid == Process.ROOT_UID || uid == Process.SHELL_UID || uid == Process.SYSTEM_UID', 'uid == Process.ROOT_UID || uid == Process.SYSTEM_UID'),
    ('shell holds every permission', 'return SHELL_PERMISSIONS.contains(permission);', 'return true;'),
    ('shell holds no permission', 'return SHELL_PERMISSIONS.contains(permission);', 'return false;'),
    ('status ignores the domain set', '        UUID.fromString(domainSetId);\n        domains.getDomains();\n        // DomainVerificationService',
     '        UUID.fromString(domainSetId);\n        // DomainVerificationService'),
    ('ignore the domain set', '        UUID.fromString(domainSetId);\n        domains.getDomains();\n        assertApprovedUserSelector', '        UUID.fromString(domainSetId);\n        assertApprovedUserSelector'),
    ('empty URI bundle deferred', '        if (domainToGroupsBundle.isEmpty()) {\n            return;\n        }\n', ''),
    ('URI groups need the agent', 'public Bundle getUriRelativeFilterGroups(String packageName, List<String> domains) {\n',
     'public Bundle getUriRelativeFilterGroups(String packageName, List<String> domains) {\n        assertApprovedVerifier();\n'),
    ('log before the owner check', '        String own = ActivityThread.currentPackageName();\n        if (packageName == null',
     '        AdapterLog.routedFirst(ROUTED_USER_STATE);\n        String own = ActivityThread.currentPackageName();\n        if (packageName == null'),
    ('constant host count', '"map", domains.size()', '"map", 3'),
    ('privileged caller gets a fake list', '        assertApprovedVerifier();\n        throw deferred("queryValidVerificationPackageNames");',
     '        assertApprovedVerifier();\n        if (true) return new java.util.ArrayList<>();\n        throw deferred("queryValidVerificationPackageNames");'),
]


def write(root, qualified_name, declaration):
    path = root / (qualified_name.replace('.', '/') + '.java')
    path.parent.mkdir(parents=True, exist_ok=True)
    package, _, _ = qualified_name.rpartition('.')
    path.write_text((f'package {package};\n' if package else '') + 'public ' + declaration)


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


def main():
    bases = (Path(os.environ.get('AOSP_ROOT', Path.home() / 'aosp')), Path('~/aosp'))
    aosp = next((p for p in bases if (p / AIDL).is_file()), None)
    if aosp is None:
        print(f'FAIL set AOSP_ROOT to the AOSP 17 tree containing {AIDL}')
        return 1
    jdk = find_jdk(aosp)
    if jdk is None:
        print('FAIL no working JDK (java and javac); set JAVA_HOME to a JDK directory')
        return 1
    fails = []
    for path, text in AOSP_PINS:
        if text not in (aosp / path).read_text():
            fails.append(f'FAIL pin {path}: {text[:70]!r}')
    constants = {}
    for name, (path, pattern) in CONSTANTS.items():
        m = re.search(pattern, (aosp / path).read_text())
        if not m:
            fails.append(f'FAIL constant {name} in {path}')
            continue
        constants[name] = m.group(1)
    # What com.android.shell holds among the permissions the adapter checks: requested in its manifest, and the
    # internal|privileged DOMAIN_VERIFICATION_AGENT also allowlisted in its privapp-permissions entry.
    shell = (aosp / 'frameworks/base/packages/Shell/AndroidManifest.xml').read_text()
    for name, held in (('DOMAIN_VERIFICATION_AGENT', True), ('QUERY_ALL_PACKAGES', True), ('INTERACT_ACROSS_USERS', True),
                       ('UPDATE_DOMAIN_VERIFICATION_USER_SELECTION', False),
                       ('QUERY_DOMAIN_VERIFICATION', False), ('INTENT_FILTER_VERIFICATION_AGENT', False)):
        if bool(re.search(r'<uses-permission android:name="android\.permission\.%s"' % name, shell)) != held:
            fails.append(f'FAIL pin Shell manifest: {name} {"requested" if held else "absent"}')
    core = (aosp / 'frameworks/base/core/res/AndroidManifest.xml').read_text()
    if not re.search(r'<permission android:name="android\.permission\.DOMAIN_VERIFICATION_AGENT"\s+'
                     r'android:protectionLevel="internal\|privileged" />', core):
        fails.append('FAIL pin core manifest: DOMAIN_VERIFICATION_AGENT is internal|privileged')
    privapp = (aosp / 'frameworks/base/data/etc/privapp-permissions-platform.xml').read_text()
    block = re.search(r'<privapp-permissions package="com\.android\.shell">(.*?)</privapp-permissions>', privapp, re.S)
    if not block or '<permission name="android.permission.DOMAIN_VERIFICATION_AGENT"/>' not in block.group(1):
        fails.append('FAIL pin privapp allowlist: com.android.shell DOMAIN_VERIFICATION_AGENT')
    if not re.search(r'case "domain_verification":\s+return getAdapterBinder\('
                     r'"adapter\.domainverification\.DomainVerificationManagerAdapter"\);', ROUTE.read_text()):
        fails.append('FAIL domain_verification Binder route missing')
    if fails:
        print('\n'.join(fails))
        return 1
    intent_filter = (aosp / (CORE + 'content/IntentFilter.java')).read_text()
    handles = re.findall(r'^    public final boolean handlesWebUris\(boolean onlyWebSchemes\) \{\n.*?^    \}',
                         intent_filter, re.M | re.S)
    if len(handles) != 1:
        print('FAIL AOSP IntentFilter.handlesWebUris not found once')
        return 1
    aidl = re.sub(r'/\*.*?\*/|//[^\n]*', '', (aosp / AIDL).read_text(), flags=re.S)
    methods = re.sub(r'@\w+\s*|\bin\s+', '', aidl[aidl.index('{') + 1:aidl.rindex('}')])
    binder = ('interface IDomainVerificationManager {\n'
              '    abstract class Stub implements IDomainVerificationManager {}\n' + methods + '}\n')
    binder = '\n'.join(re.findall(r'^import [^;]+;', aidl, re.M)) + '\npublic ' + binder
    sources = types(constants, handles[0])
    # android.util.Patterns as AOSP ships it; only its Ravenwood test annotation is dropped.
    patterns = re.sub(r'@android\.ravenwood\.annotation\.\w+\s*', '', (aosp / (CORE + 'util/Patterns.java')).read_text())

    def compile_run(adapter_text):
        return run_with(jdk, sources, binder, patterns, adapter_text)

    adapter = ADAPTER.read_text()
    result = compile_run(adapter)
    if result.returncode:
        print(result.stdout + result.stderr, end='')
        return 1
    print(result.stdout, end='')
    print(f'pins: {len(AOSP_PINS)} AOSP texts, {len(constants)} constants')
    if '--selftest-mutations' in sys.argv:
        killed = 0
        for name, old, new in MUTATIONS:
            if adapter.count(old) != 1:
                print(f'MUTATION BADPAT {name} ({adapter.count(old)})')
                continue
            result = compile_run(adapter.replace(old, new))
            failed = result.returncode != 0 and 'AssertionError' in result.stderr
            killed += failed
            print(f'MUTATION {"KILLED" if failed else "SURVIVED"} {name}')
        print(f'mutations: {killed}/{len(MUTATIONS)} killed')
        if killed != len(MUTATIONS):
            return 1
    print('host_domain_verification_test: PASS')
    return 0


def run_with(jdk, sources, binder, patterns, adapter):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name, declaration in sources.items():
            write(root, name, declaration)
        target = root / 'android/content/pm/verify/domain/IDomainVerificationManager.java'
        target.write_text('package android.content.pm.verify.domain;\n' + binder)
        (root / 'android/util').mkdir(parents=True, exist_ok=True)
        (root / 'android/util/Patterns.java').write_text(patterns)
        (root / 'Main.java').write_text(HARNESS)
        path = root / 'adapter/domainverification/DomainVerificationManagerAdapter.java'
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(adapter)
        out = root / 'classes'
        files = [str(p) for p in root.rglob('*.java')]
        compiled = subprocess.run([str(jdk / 'javac'), '-nowarn', '-d', str(out)] + files,
                                  capture_output=True, text=True)
        if compiled.returncode:
            return compiled
        return subprocess.run([str(jdk / 'java'), '-cp', str(out), 'Main'], capture_output=True, text=True)


if __name__ == '__main__':
    sys.exit(main())
