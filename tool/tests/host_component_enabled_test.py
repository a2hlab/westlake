#!/usr/bin/env python3
"""Host test of the component enabled rule (adapter.packagemanager.ComponentEnabledPolicy) and of the provider
acquire decision (adapter.contentprovider.ProviderAcquireDecision).

ComponentEnabledPolicy has no Android types: it is AOSP 17 PackageUserStateUtils.isEnabled (application setting at
DEFAULT) plus the per-process store of setComponentEnabledSetting writes with PackageManagerService's rules for a
component.  This test pins that rule; the resolver wiring (AndroidPackageResolver: get*Info, resolveContentProvider,
the provider lists of queryContentProviders and bindApplication, the intent queries) is compiled by the jar build,
and the device run covers bindApplication (AlipayGphone's disabled HMS provider).

JDK: $JAVA_HOME/bin, else an AOSP prebuilt jdk21 (~/aosp or the aosp.17.0.0.r1 checkout), else PATH.
Run: python3 tool/tests/host_component_enabled_test.py
"""
import os
from pathlib import Path
import platform
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / 'src/framework/app-bridge/package-manager/java/ComponentEnabledPolicy.java'
SRC_DECISION = ROOT / 'src/framework/app-bridge/contentprovider/java/ProviderAcquireDecision.java'


def jdk_bin():
    if os.environ.get('JAVA_HOME'):
        return Path(os.environ['JAVA_HOME']) / 'bin'
    archs = ('darwin-arm64', 'darwin-x86') if platform.system() == 'Darwin' else ('linux-x86',)
    for base in (Path.home() / 'aosp', Path.home() / 'aosp'):
        for arch in archs:
            p = base / 'prebuilts/jdk/jdk21' / arch / 'bin'
            if (p / 'javac').exists():
                return p
    return Path(shutil.which('javac')).parent


# Each case is checked by the Java driver; a failing case prints FAIL and the run exits 1.
DRIVER = r'''
package adapter.packagemanager;

public final class Driver {
    static int failed = 0, passed = 0;
    static void check(String name, boolean got, boolean want) {
        if (got == want) { passed++; } else { failed++; System.out.println("FAIL " + name + " got=" + got + " want=" + want); }
    }
    static void checkEq(String name, Object got, Object want) {
        if (got.equals(want)) { passed++; } else { failed++; System.out.println("FAIL " + name + " got=" + got + " want=" + want); }
    }
    static boolean threw(Runnable r) { try { r.run(); return false; } catch (IllegalArgumentException e) { return true; } }
    static boolean threwType(Runnable r, Class<? extends Throwable> t) { try { r.run(); return false; } catch (Throwable e) { return t.isInstance(e); } }

    public static void main(String[] a) {
        final long NONE = 0, MDC = ComponentEnabledPolicy.MATCH_DISABLED_COMPONENTS;
        final long MDUU = ComponentEnabledPolicy.MATCH_DISABLED_UNTIL_USED_COMPONENTS;
        String k = ComponentEnabledPolicy.key("com.eg.app", "com.eg.app.Prov");
        String other = ComponentEnabledPolicy.key("com.eg.app", "com.eg.app.Other");

        // key = ComponentName.flattenToShortString()
        checkEq("key short form", k, "com.eg.app/.Prov");
        checkEq("key other package", ComponentEnabledPolicy.key("com.eg.app", "com.huawei.hms.update.provider.UpdateProvider"),
                "com.eg.app/com.huawei.hms.update.provider.UpdateProvider");
        checkEq("key prefix not at a dot", ComponentEnabledPolicy.key("com.eg.app", "com.eg.apple.X"), "com.eg.app/com.eg.apple.X");
        checkEq("key equal to package", ComponentEnabledPolicy.key("com.eg", "com.eg"), "com.eg/com.eg");
        check("key null", ComponentEnabledPolicy.key(null, "x") == null, true);

        // manifest values only (no setting written)
        check("manifest enabled", ComponentEnabledPolicy.isEnabled(true, true, k, NONE), true);
        check("manifest android:enabled=false", ComponentEnabledPolicy.isEnabled(true, false, k, NONE), false);
        check("application android:enabled=false", ComponentEnabledPolicy.isEnabled(false, true, k, NONE), false);
        check("both false", ComponentEnabledPolicy.isEnabled(false, false, k, NONE), false);
        check("MATCH_DISABLED_COMPONENTS, component false", ComponentEnabledPolicy.isEnabled(true, false, k, MDC), true);
        check("MATCH_DISABLED_COMPONENTS, application false", ComponentEnabledPolicy.isEnabled(false, false, k, MDC), true);
        check("MATCH_DISABLED_UNTIL_USED alone does not match a disabled component",
              ComponentEnabledPolicy.isEnabled(true, false, k, MDUU), false);
        check("null key falls back to manifest", ComponentEnabledPolicy.isEnabled(true, false, null, NONE), false);

        // explicit settings (PackageManagerService.setEnabledSettingInternalLocked for a component)
        checkEq("set ENABLED", ComponentEnabledPolicy.set(k, ComponentEnabledPolicy.COMPONENT_ENABLED_STATE_ENABLED),
                ComponentEnabledPolicy.Write.STORED);
        check("ENABLED overrides manifest false", ComponentEnabledPolicy.isEnabled(true, false, k, NONE), true);
        check("ENABLED does not override application false", ComponentEnabledPolicy.isEnabled(false, false, k, NONE), false);
        check("setting is per component", ComponentEnabledPolicy.isEnabled(true, false, other, NONE), false);
        checkEq("get after ENABLED", ComponentEnabledPolicy.get(k), ComponentEnabledPolicy.COMPONENT_ENABLED_STATE_ENABLED);

        checkEq("set DISABLED", ComponentEnabledPolicy.set(k, ComponentEnabledPolicy.COMPONENT_ENABLED_STATE_DISABLED),
                ComponentEnabledPolicy.Write.STORED);
        check("DISABLED overrides manifest true", ComponentEnabledPolicy.isEnabled(true, true, k, NONE), false);
        check("DISABLED still matched with MATCH_DISABLED_COMPONENTS", ComponentEnabledPolicy.isEnabled(true, true, k, MDC), true);
        checkEq("get after DISABLED", ComponentEnabledPolicy.get(k), ComponentEnabledPolicy.COMPONENT_ENABLED_STATE_DISABLED);

        checkEq("DISABLED_USER invalid for a component",
                ComponentEnabledPolicy.set(k, ComponentEnabledPolicy.COMPONENT_ENABLED_STATE_DISABLED_USER),
                ComponentEnabledPolicy.Write.IGNORED_INVALID_FOR_COMPONENT);
        checkEq("DISABLED_UNTIL_USED invalid for a component",
                ComponentEnabledPolicy.set(k, ComponentEnabledPolicy.COMPONENT_ENABLED_STATE_DISABLED_UNTIL_USED),
                ComponentEnabledPolicy.Write.IGNORED_INVALID_FOR_COMPONENT);
        checkEq("invalid writes leave the previous setting", ComponentEnabledPolicy.get(k),
                ComponentEnabledPolicy.COMPONENT_ENABLED_STATE_DISABLED);
        check("out-of-range state throws", threw(() -> ComponentEnabledPolicy.set("x/.Y", 5)), true);
        check("negative state throws", threw(() -> ComponentEnabledPolicy.set("x/.Y", -1)), true);

        checkEq("set DEFAULT restores", ComponentEnabledPolicy.set(k, ComponentEnabledPolicy.COMPONENT_ENABLED_STATE_DEFAULT),
                ComponentEnabledPolicy.Write.RESTORED);
        check("after DEFAULT the manifest decides (true)", ComponentEnabledPolicy.isEnabled(true, true, k, NONE), true);
        check("after DEFAULT the manifest decides (false)", ComponentEnabledPolicy.isEnabled(true, false, k, NONE), false);
        checkEq("get after DEFAULT", ComponentEnabledPolicy.get(k), ComponentEnabledPolicy.COMPONENT_ENABLED_STATE_DEFAULT);
        checkEq("get never set", ComponentEnabledPolicy.get(other), ComponentEnabledPolicy.COMPONENT_ENABLED_STATE_DEFAULT);
        checkEq("get null key", ComponentEnabledPolicy.get(null), ComponentEnabledPolicy.COMPONENT_ENABLED_STATE_DEFAULT);

        // setComponentEnabledSetting checks (PackageManagerService.setEnabledSettings order)
        final String P = "com.eg.app";
        checkEq("write own declared class", ComponentEnabledPolicy.checkWrite(P, P, "com.eg.app.Prov", true, true, 30, 2, "d"),
                ComponentEnabledPolicy.WriteCheck.OK);
        check("invalid state checked first (even for another package)",
              threwType(() -> ComponentEnabledPolicy.checkWrite(P, "other.pkg", "X", false, false, 30, 7, "d"), IllegalArgumentException.class), true);
        check("another package's component -> SecurityException",
              threwType(() -> ComponentEnabledPolicy.checkWrite(P, "other.pkg", "other.pkg.X", true, true, 30, 2, "d"), SecurityException.class), true);
        check("null caller -> SecurityException",
              threwType(() -> ComponentEnabledPolicy.checkWrite(null, P, "X", true, true, 30, 2, "d"), SecurityException.class), true);
        check("unknown package -> IllegalArgumentException",
              threwType(() -> ComponentEnabledPolicy.checkWrite(P, P, "X", false, false, 30, 2, "d"), IllegalArgumentException.class), true);
        check("undeclared class, targetSdk 16 -> IllegalArgumentException",
              threwType(() -> ComponentEnabledPolicy.checkWrite(P, P, ".Foo", true, false, 16, 2, "d"), IllegalArgumentException.class), true);
        checkEq("undeclared class, targetSdk 15 -> skipped",
                ComponentEnabledPolicy.checkWrite(P, P, ".Foo", true, false, 15, 2, "d"), ComponentEnabledPolicy.WriteCheck.SKIP_CLASS_MISSING);
        checkEq("DISABLED_UNTIL_USED passes the checks (set() then ignores it)",
                ComponentEnabledPolicy.checkWrite(P, P, "com.eg.app.Prov", true, true, 30, 4, "d"), ComponentEnabledPolicy.WriteCheck.OK);
        check("batch with a duplicate -> IllegalArgumentException",
              threwType(() -> ComponentEnabledPolicy.checkNoDuplicates(java.util.Arrays.asList("a/.X", "a/.Y", "a/.X")), IllegalArgumentException.class), true);
        check("batch without duplicates passes",
              threwType(() -> ComponentEnabledPolicy.checkNoDuplicates(java.util.Arrays.asList("a/.X", "a/.Y")), RuntimeException.class), false);

        // provider acquire decision (ContentProviderRegistry.acquireProvider)
        checkEq("published local provider", adapter.contentprovider.ProviderAcquireDecision.decide(true, true, null),
                adapter.contentprovider.ProviderAcquireDecision.Answer.LOCAL);
        checkEq("installed at bind -> canRunHere", adapter.contentprovider.ProviderAcquireDecision.decide(false, true, null),
                adapter.contentprovider.ProviderAcquireDecision.Answer.CAN_RUN_HERE);
        checkEq("own manifest, disabled (Alipay HMS UpdateProvider) -> null, never an OH bridge",
                adapter.contentprovider.ProviderAcquireDecision.decide(false, false, Boolean.FALSE),
                adapter.contentprovider.ProviderAcquireDecision.Answer.NONE);
        checkEq("own manifest, enabled at runtime -> canRunHere (installed on demand)",
                adapter.contentprovider.ProviderAcquireDecision.decide(false, false, Boolean.TRUE),
                adapter.contentprovider.ProviderAcquireDecision.Answer.CAN_RUN_HERE);
        checkEq("not declared by the app -> OH DataShare bridge",
                adapter.contentprovider.ProviderAcquireDecision.decide(false, false, null),
                adapter.contentprovider.ProviderAcquireDecision.Answer.OH_BRIDGE);
        checkEq("published wins over a disabled declaration",
                adapter.contentprovider.ProviderAcquireDecision.decide(true, false, Boolean.FALSE),
                adapter.contentprovider.ProviderAcquireDecision.Answer.LOCAL);
        // end-to-end on the two pieces: manifest-disabled provider, then setting ENABLED / DEFAULT
        String kp = ComponentEnabledPolicy.key(P, "com.huawei.hms.update.provider.UpdateProvider");
        boolean en = ComponentEnabledPolicy.isEnabled(true, false, kp, NONE);
        checkEq("android:enabled=false provider -> NONE", adapter.contentprovider.ProviderAcquireDecision.decide(false, false, en),
                adapter.contentprovider.ProviderAcquireDecision.Answer.NONE);
        ComponentEnabledPolicy.set(kp, ComponentEnabledPolicy.COMPONENT_ENABLED_STATE_ENABLED);
        en = ComponentEnabledPolicy.isEnabled(true, false, kp, NONE);
        checkEq("same provider after setComponentEnabledSetting(ENABLED) -> CAN_RUN_HERE",
                adapter.contentprovider.ProviderAcquireDecision.decide(false, false, en),
                adapter.contentprovider.ProviderAcquireDecision.Answer.CAN_RUN_HERE);
        ComponentEnabledPolicy.set(kp, ComponentEnabledPolicy.COMPONENT_ENABLED_STATE_DEFAULT);

        // AOSP constants (PackageManager.java)
        checkEq("MATCH_DISABLED_COMPONENTS", ComponentEnabledPolicy.MATCH_DISABLED_COMPONENTS, 0x200L);
        checkEq("MATCH_DISABLED_UNTIL_USED_COMPONENTS", ComponentEnabledPolicy.MATCH_DISABLED_UNTIL_USED_COMPONENTS, 0x8000L);

        ComponentEnabledPolicy.clearForTest();
        System.out.println("passed=" + passed + " failed=" + failed);
        System.exit(failed == 0 ? 0 : 1);
    }
}
'''


def main():
    jdk = jdk_bin()
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        drv = d / 'Driver.java'
        drv.write_text(DRIVER)
        out = d / 'classes'
        out.mkdir()
        subprocess.run([str(jdk / 'javac'), '--release', '17', '-d', str(out), str(SRC), str(SRC_DECISION), str(drv)], check=True)
        r = subprocess.run([str(jdk / 'java'), '-cp', str(out), 'adapter.packagemanager.Driver'],
                           capture_output=True, text=True)
        print(r.stdout, end='')
        if r.returncode != 0:
            print(r.stderr, end='')
        print('host_component_enabled_test: %s' % ('PASS' if r.returncode == 0 else 'FAIL'))
        return r.returncode


if __name__ == '__main__':
    raise SystemExit(main())
