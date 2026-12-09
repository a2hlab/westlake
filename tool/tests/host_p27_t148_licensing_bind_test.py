#!/usr/bin/env python3
"""Exercise the online Vending bind and Binder object exchange with host platform seams."""

import argparse
from pathlib import Path
import platform
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq  # noqa: E402
try:
    import mutanchors  # noqa: E402
except ImportError:
    mutanchors = None

TESTS = Path(__file__).resolve().parent
JAVA = TESTS.parents[1] / "src/framework/app-bridge/activity/java"
FIXTURE = TESTS / "gms_d2/licensing"
PEER = "D2PeerIdentity"
REMOTE = "D2RemoteServiceBindings"
ROUTER = "D2ServiceRouter"
SCHEDULER = "AppSchedulerBridge"
RETURN_BASE = "6bcccfeaa7d3ed7b3d9636811387331e917f5b5f"
PRODUCTION = (
    PEER, REMOTE, ROUTER, SCHEDULER, "D2AndroidHandleTransport", "D2BinderProxy", "D2BinderSession",
    "D2Channel", "D2Frame", "D2HandleTransport", "D2OperationPermission", "D2ParcelCodec",
    "D2ReconnectingBinding", "D2SocketTransport",
)
MAIN_REJECTS_BACKGROUND = "main-rejects-background"
MODES = ("admission", "online", "background", "commit-catalogue", "listener-generation",
         MAIN_REJECTS_BACKGROUND)
UNDER_SERVICE_LOCK = (
    "            synchronized (manager) {\n"
    "                D2UnixSocket.remainingMillis(deadline);\n"
    '                if (!isEnabled(info)) throw new IOException("D2 service was disabled");\n'
    "                caller.validateBindPermission(authorized);"
)
MUTANTS = (
    ("M1-request", PEER, "!requestingApk.requestedPermissions.contains(permission)", "false",
     "admission", "missing-request"),
    ("M2-bms-pin", PEER, "VENDING_SIGNER.equals(fingerprint(installed.fingerprint()))", "true",
     "admission", "missing-bms-signer"),
    ("M2-listener-pin", PEER, "VENDING_SIGNER.equals(fingerprint(installed.fingerprint()))", "true",
     "online", "wrong-owner-listener"),
    ("M2-process", PEER, "&& matchesProcess(self, installed, process)", "&& true",
     "online", "wrong-process-listener"),
    ("M3-route-scope", PEER, 'CHECK_LICENSE.equals(permission) && VENDING.equals(component.getPackageName())',
     'CHECK_LICENSE.equals(permission)', "admission", "wrong-route-target"),
    ("M3-no-route", PEER, 'if (CHECK_LICENSE.equals(permission) && VENDING.equals(component.getPackageName()))',
     "if (false)", "admission", "route-license"),
    ("M3-base-mask", PEER, "(protection & PermissionInfo.PROTECTION_MASK_BASE) != PermissionInfo.PROTECTION_NORMAL",
     "protection != PermissionInfo.PROTECTION_NORMAL", "admission", "normal-instant-granted"),
    ("M3-dangerous", PEER, "(protection & PermissionInfo.PROTECTION_MASK_BASE) != PermissionInfo.PROTECTION_NORMAL",
     "false", "admission", "dangerous-instant"),
    ("M3-privileged", PEER, "(protection & ~(PermissionInfo.PROTECTION_MASK_BASE\n"
                            "                            | PermissionInfo.PROTECTION_FLAG_INSTANT)) != 0",
     "false", "admission", "privileged-flag"),
    ("M3-unrelated-permission", PEER,
     "CHECK_LICENSE.equals(permission) && isLicensingTarget(target)",
     "permission != null && VENDING.equals(target.owner.packageName)", "admission", "arbitrary-normal"),
    ("M4-exported", ROUTER, "if (!target.exported)", "if (false)", "online", "not-exported"),
    ("M8-duplicate", PEER, "if (definingPackage != null || entry.tree)", "if (entry.tree)",
     "admission", "duplicate-definition"),
    ("M8-snapshot", PEER, "if (!packages.equals(latest))", "if (false)",
     "admission", "catalogue-drift"),
    ("M8-caller-generation", PEER, "        requireCurrentInstallation(caller);\n        if (licensing != null) captureCatalogue.accept(packages);",
     "        if (licensing != null) captureCatalogue.accept(packages);", "admission", "caller-drift"),
    ("M8-listener-generation", REMOTE, " || (expected != null && !expected.equals(installed))",
     "", "listener-generation", "listener-generation-drift"),
    ("M8-client-release", REMOTE, "clientBinds -= removed.size();", "clientBinds -= 0;",
     "online", "client-unbind"),
    ("M8-server-release", REMOTE, "LocalServiceManager.getInstance().unbindLocalService(id);",
     "java.util.Objects.requireNonNull(connection);", "online", "server-unbind"),
    ("A1-scheduler-process", SCHEDULER,
     "D2RemoteServiceBindings.processNameForBind(\n                    bundleName, processName, appInfo)",
     "appInfo.processName != null ? appInfo.processName : bundleName",
     "background", "background-bind-process"),
    ("A1-feature-gate", REMOTE, '":background").equals(process) || !available()',
     '":background").equals(process)', "background", "background-feature-off"),
    ("A1-main-hosts-background", REMOTE,
     "if (info.processName != null && !info.processName.isEmpty()) return info.processName;",
     'if ((D2PeerIdentity.VENDING + ":background").equals(info.processName)\n'
     '                && D2PeerIdentity.VENDING.equals(ActivityThread.currentProcessName())) {\n'
     '            return D2PeerIdentity.VENDING;\n'
     '        }\n'
     '        if (info.processName != null && !info.processName.isEmpty()) return info.processName;',
     MAIN_REJECTS_BACKGROUND, "main-cannot-dispatch-background"),
    ("A2-omit-readback", REMOTE, "caller.validateBindPermission(authorized);", "",
     "commit-catalogue", "commit-no-dispatch"),
    ("A2-read-before-lock", REMOTE, UNDER_SERVICE_LOCK,
     "            caller.validateBindPermission(authorized);\n"
     + UNDER_SERVICE_LOCK.rsplit("\n", 1)[0], "commit-catalogue", "commit-no-dispatch"),
    ("action-forward", REMOTE, "if (!action.isEmpty()) targetIntent.setAction(action);",
     "", "online", "action-forward:LicensingService"),
)


def with_native_fixtures(name, text):
    shims = {
        PEER: (
            ("private static native boolean nativeMatchesProcess(int pid, int uid, int token,\n"
             "            String bundle, String process);",
             "private static boolean nativeMatchesProcess(int pid, int uid, int token, String bundle, String process) {"
             " return PackageManagerAdapter.matchesProcess(pid, uid, token, bundle, process); }"),
            ("private static native int nativePermissionState(int token, String ohPermission);",
             "private static int nativePermissionState(int token, String ohPermission) { return -2; }"),
        ),
        "D2ParcelCodec": (
            ("static native boolean available();", "static boolean available() { return true; }"),
            ("private static native Snapshot snapshot(Parcel parcel) throws IOException;",
             "private static Snapshot snapshot(Parcel parcel) {"
             " return new Snapshot(parcel.snapshotBytes(), parcel.snapshotSlots()); }"),
        ),
    }
    for old, new in shims.get(name, ()):
        if text.count(old) != 1:
            raise ValueError(f"native fixture anchor for {name} changed")
        text = text.replace(old, new, 1)
    return text


def scheduler_bind_projection(source):
    # Compile the actual process selection and bindApplication argument.
    # Android's unrelated scheduler dependencies stay outside this fixture.
    selection = re.search(r"String processNameForBind\s*=.*?;", source, re.S).group()
    argument = re.search(r"appThread\.bindApplication\(\s*(\w+),", source).group(1)
    return f"""package adapter.activity;
import android.content.pm.ApplicationInfo;
final class SchedulerBindProjection {{
    static String bindProcess(String bundleName, String processName, ApplicationInfo appInfo) {{
        {selection}
        return {argument};
    }}
}}
"""


def replay(jdk, sources, modes, working, expected=None):
    with tempfile.TemporaryDirectory(prefix="t148-", dir=working) as tmp:
        root = Path(tmp)
        inputs = []
        for name, source in sources.items():
            if name == SCHEDULER:
                path = root / "SchedulerBindProjection.java"
                path.write_text(scheduler_bind_projection(source))
            else:
                path = root / (name + ".java")
                path.write_text(with_native_fixtures(name, source))
            inputs.append(path)
        fixtures = sorted(path for path in FIXTURE.rglob("*.java") if not path.name.startswith("._"))
        subprocess.run([jdk / "javac", "--release", "17", "-d", root, *inputs, *fixtures],
                       check=True, timeout=60)
        for index, mode in enumerate(modes):
            result = subprocess.run([jdk / "java", "-cp", root, "adapter.activity.LicensingBindTest",
                                     FIXTURE / "vending.pem", root / (mode + ".apk"), mode],
                                    text=True, capture_output=True, timeout=25)
            if expected and index == len(modes) - 1:
                markers = [line.removeprefix("Exception in thread \"main\" java.lang.AssertionError: ")
                           for line in result.stderr.splitlines()
                           if line.startswith("Exception in thread \"main\" java.lang.AssertionError: ")]
                return result.returncode == 1 and expected in markers
            if result.returncode:
                raise RuntimeError(result.stdout + result.stderr)
            print(result.stdout, end="", flush=True)
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    checks = parser.add_mutually_exclusive_group()
    checks.add_argument("--selftest-mutations", action="store_true")
    checks.add_argument("--contrast-return-base", action="store_true")
    parser.add_argument("--work", type=Path)
    options = parser.parse_args()
    sources = {name: (JAVA / (name + ".java")).read_text() for name in PRODUCTION}
    if options.contrast_return_base:
        root = TESTS.parents[1]
        old = {
            name: subprocess.check_output(
                ["git", "show", RETURN_BASE + ":" + str((JAVA / (name + ".java")).relative_to(root))],
                cwd=root, text=True)
            for name in PRODUCTION
        }
        jdk = hostreq.jdk_bin(__file__)
        print(f"BASE {RETURN_BASE}", flush=True)
        for mode, marker in (("background", "background-bind-process"),
                             ("commit-catalogue", "commit-no-dispatch")):
            if not replay(jdk, old, (mode,), options.work, marker):
                raise AssertionError(f"old candidate did not fail at {marker}")
            print(f"OLD_CASE_FAILED {marker}", flush=True)
        return 0
    scheduler = sources[SCHEDULER]
    for call in ("ensureBindApplication(activityThread, bundleName, processName, ohConfigKv);",
                 "ensureBindApplicationLocked(activityThread, bundleName, processName, ohConfigKv);"):
        if call not in scheduler:
            raise AssertionError("OH scheduler process name stopped before bind: " + call)
    bind_hook = (TESTS.parents[1] / "src/aosp_patches/frameworks/base/core/java/android/app"
                 / "ActivityThread.gms-d2.java.patch")
    if ".invoke(null, app, data.processName);" not in bind_hook.read_text():
        raise AssertionError("ActivityThread did not pass the bound process to the D2 listener")
    if options.selftest_mutations:
        if mutanchors is None:
            print("mutanchors unavailable", file=sys.stderr)
            return 1
        anchors = [mutanchors.check(label, sources[name], before)
                   for label, name, before, _after, _mode, _marker in MUTANTS]
        mutanchors.done(len(MUTANTS))
        if not all(anchors):
            return 1
    jdk = hostreq.jdk_bin(__file__)
    print(f"HOST {platform.node()} {platform.system()} {platform.machine()} {jdk}", flush=True)
    replay(jdk, sources, MODES, options.work)
    if options.selftest_mutations:
        killed = 0
        for label, name, before, after, mode, marker in MUTANTS:
            mutant = sources.copy()
            mutant[name] = sources[name].replace(before, after, 1)
            if mode == MAIN_REJECTS_BACKGROUND:
                # The intended failure runs last. Every other mode must pass on the same mutant.
                print(f"{label} checking unaffected modes before {mode}", flush=True)
                modes = MODES
            else:
                modes = (mode,)
            dead = replay(jdk, mutant, modes, options.work, marker)
            killed += dead
            print(f"{label} {'KILLED' if dead else 'SURVIVED'} {marker}", flush=True)
        print(f"MUTANTS {killed}/{len(MUTANTS)} KILLED", flush=True)
        return int(killed != len(MUTANTS))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
