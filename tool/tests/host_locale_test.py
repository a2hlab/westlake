#!/usr/bin/env python3
"""Host test of the locale service (adapter.locale.LocaleLogic, adapter.activity.AppLocaleOverride), S3, R-ADP-052.

LocaleLogic has no Android types: its platform side is the Host interface, replaced here by a fake (caller uid,
package -> uid table, granted permissions, system locales, the app's resource LocaleConfig, a language+script
matcher, and recorders for configuration re-dispatch, ACTION_LOCALE_CHANGED and the log).  AppLocaleOverride runs on
a temporary data directory.  The checks are AOSP 17 LocaleManagerService semantics for an app caller
(frameworks/base android-17.0.0_r1): requireNonNull, "Unknown package" IllegalArgumentException, CHANGE_CONFIGURATION /
READ_APP_SPECIFIC_LOCALES / SET_APP_SPECIFIC_LOCALECONFIG / INTERACT_ACROSS_USERS before anything about another
package or user (then UnsupportedOperationException, [PARTIAL] once), the empty list as "none", store-then-apply, a
real change only re-applying and notifying, persistence across a bind, a failed store changing nothing, the override
LocaleConfig (same one ignored; removeUnsupportedAppLocales on a new or removed override, with the resource config or
none), and getSystemLocales from the global configuration.

Source audit of LocaleManagerAdapter / AppSchedulerBridge / OHServiceManager (they need the real framework, so the jar
build compiles them): every AOSP 17 ILocaleManager method is overridden and goes through the logic; the converter
applies the override and the global configuration leaves it out; the "locale" route.

--selftest-mutations applies MUTATIONS one at a time to a copy of the sources; each must make this test fail.
JDK: hostreq.jdk_bin -- JAVA_HOME, else the first JDK that runs here (T121); none: SKIP rc 77.
Run: python3 tool/tests/host_locale_test.py [--selftest-mutations]
"""
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
LOGIC = 'src/framework/app-bridge/locale/java/LocaleLogic.java'
STORE = 'src/framework/app-bridge/activity/java/AppLocaleOverride.java'
ADAPTER = 'src/framework/app-bridge/locale/java/LocaleManagerAdapter.java'
BRIDGE = 'src/framework/app-bridge/activity/java/AppSchedulerBridge.java'
SM = 'src/framework/app-bridge/core/java/OHServiceManager.java'
IU = 'src/framework/app-bridge/core/java/IncomingUser.java'
DISPATCHER = 'src/framework/app-bridge/activity/java/ConfigurationChangeDispatcher.java'
AMS = 'src/framework/app-bridge/activity/java/ActivityManagerAdapter.java'


sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq  # noqa: E402


def jdk_bin():
    return hostreq.jdk_bin('host_locale_test.py')   # a JDK that runs here, else SKIP (T121)


TEST = r'''
package adapter.locale;

import adapter.activity.AppLocaleOverride;
import java.io.File;
import java.lang.reflect.Method;
import java.nio.file.Files;
import java.util.*;

public class LocaleHostTest {
    static int fails = 0, n = 0;
    static void check(boolean ok, String what) { n++; if (!ok) { fails++; System.out.println("FAIL  " + what); } }
    static void eq(Object got, Object want, String what) {
        boolean ok = Objects.equals(got, want);
        check(ok, what + (ok ? "" : "  got=" + got + " want=" + want));
    }
    interface Body { void run() throws Exception; }
    static String thrown(Body b) {
        try { b.run(); return "none"; } catch (Exception e) { return e.getClass().getSimpleName() + ": " + e.getMessage(); }
    }

    static class Fake implements LocaleLogic.Host {
        int uid = 10123, user = 0;
        String own = "com.example.app", system = "en-US", resource = null;
        Set<String> perms = new HashSet<>();
        Map<String, Integer> pkgs = new HashMap<>();
        List<String> applied = new ArrayList<>(), sent = new ArrayList<>(), log = new ArrayList<>(), events = new ArrayList<>();
        Fake() { pkgs.put(own, 10123); pkgs.put("com.other", 10200); }
        public int callingUid() { return uid; }
        public int userId() { return user; }
        public String ownPackage() { return own; }
        public int packageUid(String p) { Integer u = pkgs.get(p); return u == null ? -1 : u; }
        public void enforcePermission(String p, String m) {
            if (!perms.contains(p)) throw new SecurityException(m + ": Neither user " + uid + " nor current process has " + p + ".");
        }
        public String systemLocales() { return system; }
        public String resourceLocaleConfig() { return resource; }
        // the language part decides here (the device uses LocaleList.matchesLanguageAndScript)
        public boolean matchesLanguageAndScript(String s, String d) { return s.split("-")[0].equals(d.split("-")[0]); }
        public boolean hasPermission(String p) { return perms.contains(p); }
        // the device posts `after` behind the configuration dispatch; here it runs right after the apply
        public void applyConfiguration(String why, Runnable after) {
            applied.add(AppLocaleOverride.currentLocales()); events.add("apply"); after.run();
        }
        public void broadcastLocaleChanged(String p, String t) { sent.add(p + "=" + t); events.add("send"); }
        public void logPartial(String m) { log.add(m); }
        int count(String s) { int c = 0; for (String l : log) if (l.contains(s)) c++; return c; }
    }

    static void reset(String dir) throws Exception {
        Method m = AppLocaleOverride.class.getDeclaredMethod("resetForTest", String.class);
        m.setAccessible(true);
        m.invoke(null, dir);
    }

    public static void main(String[] a) throws Exception {
        File dir = Files.createTempDirectory("locale").toFile();
        reset(dir.getPath());
        Fake h = new Fake();
        LocaleLogic l = new LocaleLogic(h);
        String P = h.own;
        // application locales
        eq(l.getApplicationLocales(P, 0), "", "get before any set: the empty list (getEmptyLocaleList)");
        l.setApplicationLocales(P, 0, "fr-FR,en");
        eq(l.getApplicationLocales(P, 0), "fr-FR,en", "set then get");
        eq(h.applied, List.of("fr-FR,en"), "set: stored first, then the configuration re-applied once");
        eq(h.sent, List.of(P + "=fr-FR,en"), "set: ACTION_LOCALE_CHANGED to the package once");
        eq(h.events, List.of("apply", "send"), "ACTION_LOCALE_CHANGED only after the configuration is applied (AOSP commits first)");
        eq(h.count("other processes of the package keep their locales"), 1, "multi-process [PARTIAL] once");
        l.setApplicationLocales(P, 0, "fr-FR,en");
        eq(h.applied.size() + "/" + h.sent.size(), "1/1", "the same list again: no config change, no broadcast");
        // persistence across a bind
        eq(AppLocaleOverride.loadAtBind(dir.getPath()), null, "re-bind reads the stored list cleanly");
        eq(AppLocaleOverride.currentLocales(), "fr-FR,en", "persisted across a bind");
        l.setApplicationLocales(P, 0, "");
        eq(l.getApplicationLocales(P, 0), "", "the empty list clears");
        eq(h.sent.get(h.sent.size() - 1), P + "=", "clearing notifies with the empty list");
        // argument and ownership checks
        eq(thrown(() -> l.setApplicationLocales(null, 0, "fr")), "NullPointerException: null", "null package: NPE");
        eq(thrown(() -> l.setApplicationLocales(P, 0, null)), "NullPointerException: null", "null locales: NPE");
        eq(thrown(() -> l.getApplicationLocales("not.installed", 0)), "IllegalArgumentException: Unknown package: not.installed for user 0",
           "unknown package: IllegalArgumentException");
        eq(thrown(() -> l.setApplicationLocales("com.other", 0, "fr")),
           "SecurityException: setApplicationLocales: Neither user 10123 nor current process has android.permission.CHANGE_CONFIGURATION.",
           "another package without CHANGE_CONFIGURATION: SecurityException");
        eq(thrown(() -> l.getApplicationLocales("com.other", 0)),
           "SecurityException: getApplicationLocales: Neither user 10123 nor current process has android.permission.READ_APP_SPECIFIC_LOCALES.",
           "another package without READ_APP_SPECIFIC_LOCALES: SecurityException");
        h.perms.add(LocaleLogic.CHANGE_CONFIGURATION);
        String other = thrown(() -> l.setApplicationLocales("com.other", 0, "fr"));
        check(other.startsWith("UnsupportedOperationException: locale: setApplicationLocales for com.other is not available here"), "another package with the permission: UOE, " + other);
        l.setApplicationLocales(P, 0, "de");   // the own package with the permission held is still the own path
        eq(AppLocaleOverride.currentLocales(), "de", "own package unaffected by the other-package refusal");
        h.perms.clear();
        String denial = "SecurityException: Permission Denial: getApplicationLocales asks to run as user %d but is calling from uid u0a123; "
                + "this requires android.permission.INTERACT_ACROSS_USERS_FULL or android.permission.INTERACT_ACROSS_USERS";
        eq(thrown(() -> l.getApplicationLocales(P, 10)), String.format(denial, 10), "another user without INTERACT_ACROSS_USERS: handleIncomingUser's denial");
        eq(thrown(() -> l.getApplicationLocales(P, -2)), String.format(denial, -2), "USER_CURRENT without the permission: denied, as AOSP");
        eq(l.getApplicationLocales(P, -3), AppLocaleOverride.currentLocales(), "USER_CURRENT_OR_SELF without the permission: the caller's own user");
        eq(thrown(() -> l.getApplicationLocales(P, -1)), String.format(denial, -1), "USER_ALL without the permission: denied first");
        h.perms.add(LocaleLogic.INTERACT_ACROSS_USERS);
        check(thrown(() -> l.getApplicationLocales(P, 10)).startsWith("UnsupportedOperationException"), "another user with the permission: UOE");
        eq(l.getApplicationLocales(P, -2), AppLocaleOverride.currentLocales(), "USER_CURRENT with the permission: the current (= own) user");
        eq(thrown(() -> l.getApplicationLocales(P, -1)), "IllegalArgumentException: Call does not support special user #-1", "USER_ALL: special user");
        h.perms.clear(); h.perms.add("android.permission.INTERACT_ACROSS_USERS_FULL");
        eq(l.getApplicationLocales(P, -2), AppLocaleOverride.currentLocales(), "only INTERACT_ACROSS_USERS_FULL granted: allowed too (#70 review)");
        check(thrown(() -> l.getApplicationLocales(P, 10)).startsWith("UnsupportedOperationException"), "FULL only, another user: UOE");
        eq(adapter.core.IncomingUser.formatUid(1000), "1000", "formatUid: a system uid is the number");
        eq(adapter.core.IncomingUser.formatUid(1010123), "u10a123", "formatUid: user 10 app");
        eq(adapter.core.IncomingUser.formatUid(99005), "u0i5", "formatUid: isolated");
        eq(adapter.core.IncomingUser.formatUid(99000), "u0ai9000", "formatUid: FIRST_ISOLATED_UID itself takes the app-zygote branch (AOSP >)");
        eq(adapter.core.IncomingUser.formatUid(90003), "u0ai3", "formatUid: app-zygote isolated");
        eq(adapter.core.IncomingUser.formatUid(101000), "u1s1000", "formatUid: a per-user system id");
        String[][] rtl = {{"ar", "true"}, {"fa-IR", "true"}, {"he", "true"}, {"iw", "true"}, {"az-Arab", "true"}, {"en,ur", "true"},
                          {"en", "false"}, {"fr-FR", "false"}, {"pa-Guru", "false"}, {"ar-Latn", "false"}, {"", "false"}};
        for (String[] c : rtl) eq(Boolean.toString(AppLocaleOverride.hasRtlTag(c[0])), c[1], "RTL report applies to '" + c[0] + "'");
        h.perms.clear();
        eq(thrown(() -> l.setApplicationLocales(P, 0, "fr;rm -rf")), "IllegalArgumentException: not a language-tag list: fr;rm -rf", "not a tag list: IAE");
        // system locales
        eq(l.getSystemLocales(), "en-US", "getSystemLocales from the global configuration");
        h.system = null;
        eq(l.getSystemLocales(), "", "no system locales: the empty list");
        // override LocaleConfig
        l.setApplicationLocales(P, 0, "fr-FR,de");
        int applied0 = h.applied.size();
        eq(l.getOverrideLocaleConfig(P, 0), null, "no override: null");
        l.setOverrideLocaleConfig(P, 0, "fr,en");
        eq(l.getOverrideLocaleConfig(P, 0), "fr,en", "override stored");
        eq(AppLocaleOverride.currentLocales(), "fr-FR", "app locales not in the new override dropped (removeUnsupportedAppLocales)");
        eq(h.applied.size(), applied0 + 1, "dropping them re-applied once");
        l.setApplicationLocales(P, 0, "de");   // setApplicationLocales does not check the LocaleConfig (LMS)
        int applied1 = h.applied.size();
        l.setOverrideLocaleConfig(P, 0, "fr,en");
        eq(AppLocaleOverride.currentLocales() + "/" + h.applied.size(), "de/" + applied1,
           "the same override again: ignored (no second removeUnsupportedAppLocales)");
        h.resource = null;
        l.setOverrideLocaleConfig(P, 0, null);
        eq(l.getOverrideLocaleConfig(P, 0), null, "override removed");
        eq(AppLocaleOverride.currentLocales(), "", "removed override, no resource LocaleConfig: app locales reset");
        l.setApplicationLocales(P, 0, "fr-FR");
        l.setOverrideLocaleConfig(P, 0, "de");
        eq(AppLocaleOverride.currentLocales(), "", "override without the app locale: reset");
        l.setApplicationLocales(P, 0, "fr-FR");
        h.resource = "fr,it";
        l.setOverrideLocaleConfig(P, 0, null);
        eq(AppLocaleOverride.currentLocales(), "fr-FR", "removed override, resource LocaleConfig contains it: kept");
        eq(thrown(() -> l.setOverrideLocaleConfig("com.other", 0, "fr")),
           "SecurityException: setOverrideLocaleConfig: Neither user 10123 nor current process has android.permission.SET_APP_SPECIFIC_LOCALECONFIG.",
           "another package's override without SET_APP_SPECIFIC_LOCALECONFIG");
        eq(h.count("ACTION_APPLICATION_LOCALE_CHANGED to the installer"), 1, "notify-others [PARTIAL] once after many changes");
        // a store that cannot persist changes nothing
        reset(null);
        String before = AppLocaleOverride.currentLocales();
        int a0 = h.applied.size();
        check(thrown(() -> l.setApplicationLocales(P, 0, "it")).startsWith("IllegalStateException"), "no data dir: IllegalStateException");
        eq(AppLocaleOverride.currentLocales() + "/" + h.applied.size(), before + "/" + a0, "failed store: nothing current, nothing applied");
        System.out.println("passed=" + (n - fails) + " failed=" + fails);
        System.exit(fails == 0 ? 0 : 1);
    }
}
'''

# AOSP 17 ILocaleManager (core/java/android/app/ILocaleManager.aidl) and what each adapter body must do.
AIDL = {
    'setApplicationLocales': r'mLogic\.setApplicationLocales\(packageName, userId, locales == null \? null : locales\.toLanguageTags\(\)\)',
    'getApplicationLocales': r'LocaleList\.forLanguageTags\(mLogic\.getApplicationLocales\(packageName, userId\)\)',
    'getSystemLocales': r'LocaleList\.forLanguageTags\(mLogic\.getSystemLocales\(\)\)',
    'setOverrideLocaleConfig': r'tags = l == null \? "" : l\.toLanguageTags\(\);.*mLogic\.setOverrideLocaleConfig\(packageName, userId, tags\)',
    'getOverrideLocaleConfig': r'tags == null \? null : new LocaleConfig\(LocaleList\.forLanguageTags\(tags\)\)',
}


def audit(root):
    out = []
    src = (root / ADAPTER).read_text()
    for name, pat in AIDL.items():
        m = re.search(r'@Override\s+public [\w.<>\[\] ]+ %s\(' % name, src)
        if not m:
            out.append('FAIL adapter: %s not overridden' % name)
            continue
        body = src[m.end():]
        depth, i = 0, body.index('{')
        for j in range(i, len(body)):
            depth += {'{': 1, '}': -1}.get(body[j], 0)
            if depth == 0:
                body = body[i:j + 1]
                break
        if not re.search(pat, body, re.S):
            out.append('FAIL adapter %s: body does not match %s' % (name, pat))
    if not re.search(r'ActivityManagerAdapter\.getInstance\(\)\.deliverToOwnReceivers\(intent\)', src):
        out.append('FAIL adapter: ACTION_LOCALE_CHANGED not delivered in-process')
    if 'intent.setPackage(packageName);' not in src or 'Intent.ACTION_LOCALE_CHANGED' not in src:
        out.append('FAIL adapter: ACTION_LOCALE_CHANGED must be explicit to the package')
    br = (root / BRIDGE).read_text()
    if 'AppLocaleOverride.loadAtBind(appInfo.dataDir)' not in br:
        out.append('FAIL AppSchedulerBridge: application locales not loaded at bind')
    if not re.search(r'String appLocales = AppLocaleOverride\.currentLocales\(\);\s*if \(!appLocales\.isEmpty\(\)\) \{.*?ll = over;\s*loc = over\.get\(0\);', br, re.S):
        out.append('FAIL AppSchedulerBridge: buildConfiguration does not apply the application locales')
    g = br[br.index('public static android.content.res.Configuration globalConfiguration()'):]
    g = g[:g.index('\n    }\n')]
    if 'AppLocaleOverride.currentLocales().isEmpty()' not in g or 'setLocalesReflectively(c, new android.os.LocaleList(loc), loc)' not in g:
        out.append('FAIL AppSchedulerBridge: globalConfiguration keeps the application locales')
    own = src[src.index('public String ownPackage()'):]
    own = own[:own.index('}')]
    if 'return ActivityThread.currentPackageName();' not in own:
        out.append('FAIL adapter: ownPackage must be ActivityThread.currentPackageName() (right inside attachBaseContext)')
    ctx = src[src.index('private static Context context()'):]
    ctx = ctx[:ctx.index('\n    }\n')]
    if ('ActivityThread.currentPackageName()' not in ctx or 'sys.createPackageContext(pkg, 0)' not in ctx
            or 'if (pkg == null || pkg.equals(sys.getPackageName())) return sys;' not in ctx):
        out.append('FAIL adapter: before the Application exists the context must be the bound package, not the system context')
    if 'AppSchedulerBridge.redispatchConfiguration(why, after);' not in src:
        out.append('FAIL adapter: the broadcast must run after the configuration dispatch')
    cd = (root / DISPATCHER).read_text()
    if not re.search(r'dispatch\(newGlobal, why\);\s*if \(after != null\) main\(\)\.post\(after\);', cd):
        out.append('FAIL ConfigurationChangeDispatcher: `after` must be posted behind the dispatch')
    am = (root / AMS).read_text()
    if 'r.performReceive(intent, 0, null, null, false, false, 0 /* sendingUser */);' not in am:
        out.append('FAIL ActivityManagerAdapter: deliverToOwnReceivers must pass null result extras')
    rd = br[br.index('public static void redispatchConfiguration(final String why, final Runnable after)'):]
    rd = rd[:rd.index('\n    }\n')]
    if not re.search(r'catch \(RuntimeException e\) \{\s*AdapterLog\.e\(TAG, why \+ ": cannot build configuration", e\);\s*if \(after != null\) after\.run\(\);\s*return;', rd):
        out.append('FAIL AppSchedulerBridge: `after` must also run when the configuration cannot be built')
    if not re.search(r'if \(!sRtlNoted && AppLocaleOverride\.hasRtlTag\(appLocales\)\) \{\s*sRtlNoted = true;\s*AdapterLog\.w\(TAG, "\[PARTIAL\] locale S3 - the layout direction is not derived', br):
        out.append('FAIL AppSchedulerBridge: the RTL limit is not reported')
    st = (root / STORE).read_text()
    if 'name + ".tmp." + Long.toHexString(System.nanoTime())' not in st:
        out.append('FAIL AppLocaleOverride: the temporary file name must be unique per writer')
    sm = (root / SM).read_text()
    if not re.search(r'case "locale":\s*return getAdapterBinder\("adapter\.locale\.LocaleManagerAdapter"\);', sm):
        out.append('FAIL OHServiceManager: "locale" not routed to LocaleManagerAdapter')
    return out


def run(root):
    fails = audit(root)
    jb = jdk_bin()
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        for pkg in ('locale', 'activity', 'core'):
            (td / 'adapter' / pkg).mkdir(parents=True)
        shutil.copy(root / LOGIC, td / 'adapter/locale/LocaleLogic.java')
        shutil.copy(root / STORE, td / 'adapter/activity/AppLocaleOverride.java')
        shutil.copy(root / IU, td / 'adapter/core/IncomingUser.java')
        (td / 'adapter/locale/LocaleHostTest.java').write_text(TEST)
        srcs = [str(td / x) for x in ('adapter/locale/LocaleLogic.java', 'adapter/activity/AppLocaleOverride.java', 'adapter/core/IncomingUser.java',
                                       'adapter/locale/LocaleHostTest.java')]
        r = subprocess.run([str(jb / 'javac'), '-d', str(td / 'cls')] + srcs, capture_output=True, text=True)
        if r.returncode:
            return fails + ['FAIL javac:\n' + r.stderr[-2000:]], 0
        r = subprocess.run([str(jb / 'java'), '-cp', str(td / 'cls'), 'adapter.locale.LocaleHostTest'],
                           capture_output=True, text=True, timeout=120)
        fails += [l for l in r.stdout.splitlines() if l.startswith('FAIL')]
        m = re.search(r'passed=(\d+) failed=(\d+)', r.stdout)
        if r.returncode and not m:
            fails.append('FAIL java rc=%d %s' % (r.returncode, r.stderr[-500:]))
        return fails, (int(m.group(1)) if m else 0)


MUTATIONS = [
    ('get returns a default locale', LOGIC, '        return AppLocaleOverride.currentLocales();\n    }\n\n    public String getSystemLocales',
     '        String c = AppLocaleOverride.currentLocales();\n        return c.isEmpty() ? "en-US" : c;\n    }\n\n    public String getSystemLocales'),
    ('unknown package accepted', LOGIC, '        if (uid < 0) {', '        if (false) {'),
    ('other package: no CHANGE_CONFIGURATION check', LOGIC, '            host.enforcePermission(CHANGE_CONFIGURATION, "setApplicationLocales");\n', ''),
    ('other package: answered as own', LOGIC, '        if (packageName.equals(host.ownPackage())) return;', '        if (true) return;'),
    ('other user accepted', IU, '        if (userId == callingUserId) return userId;\n        int target', '        if (true) return userId;\n        int target'),
    ('null locales accepted', LOGIC, '        Objects.requireNonNull(tags);\n', ''),
    ('unchanged list re-applied', LOGIC, '            return;   // PackageConfigurationUpdater.commit() == false', '            ;   // PackageConfigurationUpdater.commit() == false'),
    ('applied before stored', LOGIC, '        AppLocaleOverride.storeLocales(v);\n        host.applyConfiguration(',
     '        host.applyConfiguration("x", () -> { });\n        AppLocaleOverride.storeLocales(v);\n        host.applyConfiguration('),
    ('no broadcast', LOGIC, '                () -> host.broadcastLocaleChanged(packageName, v));', '                () -> { });'),
    ('override: unsupported locales kept', LOGIC, '        if (reset) {\n            setUnchecked', '        if (false) {\n            setUnchecked'),
    ('override: same config re-stored', LOGIC, '            return;   // LMS: "the same override, ignore it"', '            ;'),
    ('override removal ignores the resource config', LOGIC, '            removeUnsupportedAppLocales(packageName, host.resourceLocaleConfig());',
     '            removeUnsupportedAppLocales(packageName, null);'),
    ('partial said every time', LOGIC, '            if (!said.add(key)) return;', '            said.add(key);'),
    # (the store's read-back has no mutant: on a healthy file system the bytes read back always equal the ones
    # written, so dropping the check measured equivalent -- it guards a write that lies, as AppNightOverride's.)
    ('store made current before it is written', STORE, '        String v = normalize(tags);\n        write(LOCALES_FILE, v);\n        sLocales = v;',
     '        String v = normalize(tags);\n        sLocales = v;\n        write(LOCALES_FILE, v);'),
    ('tag list not validated', STORE, '        if (!t.matches("[A-Za-z0-9,_-]*")) {', '        if (false) {'),
    ('adapter: broadcast via CES', ADAPTER, 'ActivityManagerAdapter.getInstance().deliverToOwnReceivers(intent)', 'context().sendBroadcast(intent) == null ? 0 : 0'),
    ('converter ignores the override', BRIDGE, '                ll = over;\n                loc = over.get(0);', '                ll = ll;'),
    ('global config keeps the override', BRIDGE, '            setLocalesReflectively(c, new android.os.LocaleList(loc), loc);\n', ''),
    ('route dropped', SM, '            case "locale":\n', ''),
    # #70 review
    ('adapter: own package from the context (system context in attachBaseContext)', ADAPTER,
     '            return ActivityThread.currentPackageName();\n        }', '            Context ctx = context();\n            return ctx != null ? ctx.getPackageName() : null;\n        }'),
    ('adapter: system context before the Application', ADAPTER, '        if (pkg == null || pkg.equals(sys.getPackageName())) return sys;', '        if (true) return sys;'),
    ('broadcast before the configuration', LOGIC, '        host.applyConfiguration("LocaleManager.setApplicationLocales",\n                () -> host.broadcastLocaleChanged(packageName, v));',
     '        host.broadcastLocaleChanged(packageName, v);\n        host.applyConfiguration("LocaleManager.setApplicationLocales", () -> { });'),
    ('dispatcher runs after before the dispatch', DISPATCHER, '            dispatch(newGlobal, why);\n            if (after != null) main().post(after);',
     '            if (after != null) after.run();\n            dispatch(newGlobal, why);'),
    ('USER_CURRENT_OR_SELF does not fall back', IU, '            if (userId == USER_CURRENT_OR_SELF) {\n                target = callingUserId;', '            if (false) {\n                target = callingUserId;'),
    ('USER_ALL accepted', IU, '        if (target < 0) {', '        if (target < -100) {'),
    ('USER_CURRENT without permission accepted', IU, '        int target = (userId == USER_CURRENT || userId == USER_CURRENT_OR_SELF) ? callingUserId : userId;',
     '        int target = (userId == USER_CURRENT || userId == USER_CURRENT_OR_SELF) ? callingUserId : userId;\n        if (target == callingUserId) return target;'),
    ('FULL alone not enough', IU, '        boolean allow = p.has(INTERACT_ACROSS_USERS_FULL) || p.has(INTERACT_ACROSS_USERS);', '        boolean allow = p.has(INTERACT_ACROSS_USERS);'),
    ('formatUid: isolated as app', IU, '        if (isolated) {', '        if (false) {'),
    ('formatUid: system uid with a user prefix', IU, '        if (uid < FIRST_APPLICATION_UID) return Integer.toString(uid);\n', ''),
    ('after skipped on an unbuildable config', BRIDGE, '                AdapterLog.e(TAG, why + ": cannot build configuration", e);\n                if (after != null) after.run();\n                return;',
     '                AdapterLog.e(TAG, why + ": cannot build configuration", e);\n                return;'),
    ('RTL note for every locale', BRIDGE, '                if (!sRtlNoted && AppLocaleOverride.hasRtlTag(appLocales)) {', '                if (!sRtlNoted) {'),
    ('RTL table: script ignored', STORE, '            if (script != null ? RTL_SCRIPTS.contains(script) : RTL_LANGUAGES.contains(sub[0])) return true;', '            if (RTL_LANGUAGES.contains(sub[0])) return true;'),
    ('multi-process limit not said', LOGIC, '        partialOnce("multi-process",', '        if (false) partialOnce("multi-process",'),
    ('result extras passed', AMS, 'r.performReceive(intent, 0, null, null, false, false, 0 /* sendingUser */);', 'r.performReceive(intent, 0, null, intent.getExtras(), false, false, 0 /* sendingUser */);'),
    ('fixed temporary name', STORE, 'name + ".tmp." + Long.toHexString(System.nanoTime())', 'name + ".tmp" + ""'),
    ('RTL limit not said', BRIDGE, '                if (!sRtlNoted && AppLocaleOverride.hasRtlTag(appLocales)) {', '                if (false) {'),
]


def main():
    jb = jdk_bin()
    if subprocess.run([str(jb / 'javac'), '-version'], capture_output=True).returncode:
        print('host_locale_test: no JDK (javac at %s does not run); set JAVA_HOME' % jb)
        return 3
    fails, passed = run(ROOT)
    for f in fails:
        print(f)
    audit_checks = len(AIDL) + 14
    audit_fails = sum(1 for f in fails if f.startswith(('FAIL adapter', 'FAIL AppSchedulerBridge', 'FAIL OHServiceManager',
                                                       'FAIL ConfigurationChangeDispatcher', 'FAIL ActivityManagerAdapter', 'FAIL AppLocaleOverride')))
    print('passed=%d failed=%d' % (passed + audit_checks - audit_fails, len(fails)))
    if '--selftest-mutations' in sys.argv:
        survived = 0
        for name, f, a, b in MUTATIONS:
            with tempfile.TemporaryDirectory() as td:
                td = Path(td)
                for p in (LOGIC, STORE, ADAPTER, BRIDGE, SM, DISPATCHER, AMS, IU):
                    (td / p).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy(ROOT / p, td / p)
                s = (td / f).read_text()
                if s.count(a) != 1:
                    print('MUTATION BADPAT %s (%d)' % (name, s.count(a)))
                    survived += 1
                    continue
                (td / f).write_text(s.replace(a, b))
                f2, _ = run(td)
                survived += 0 if f2 else 1
                print('MUTATION %s %s%s' % ('KILLED  ' if f2 else 'SURVIVED', name, ('  <- ' + f2[0].splitlines()[0][:100]) if f2 else ''))
        print('mutations: %d survived' % survived)
        fails = fails + ['survivor'] * survived
    print('host_locale_test:', 'PASS' if not fails else 'FAIL')
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main())
