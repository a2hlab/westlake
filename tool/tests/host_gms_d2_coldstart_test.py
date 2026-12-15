#!/usr/bin/env python3
# host-suite: darwin-safe
# host-suite: covers tool/tests/host_gms_d2_coldstart_test.py tool/tests/gms_d2/coldstart/**
# host-suite: covers src/framework/app-bridge/activity/java/D2Gms*.java
# host-suite: covers src/framework/app-bridge/activity/java/GmsHeadlessLauncher.java
# host-suite: covers src/framework/app-bridge/activity/java/D2AndroidHandleTransport.java
# host-suite: covers src/framework/app-bridge/activity/java/D2RemoteServiceBindings.java
# host-suite: covers src/framework/app-bridge/activity/java/D2SocketTransport.java
# host-suite: covers src/framework/app-bridge/activity/java/D2UnixSocket.java
# host-suite: covers src/framework/app-bridge/activity/jni/d2_socket_jni.cpp
# host-suite: covers src/framework/app-bridge/package-manager/java/AndroidPackageResolver.java
# host-suite: covers src/framework/app-bridge/package-manager/java/GmsBmsCatalogue.java
# host-suite: covers src/framework/app-bridge/package-manager/java/PackageManagerAdapter.java
"""Host contract and assertion-level mutations for the D2 GMS cold-start path."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import host_gms_d2_ipc_test as d2
import hostreq
try:
    import mutanchors
except ImportError:
    mutanchors = None


COLD = d2.ROUTER.with_name("D2GmsColdstart.java")
ANDROID = COLD.with_name("D2AndroidHandleTransport.java")
INSTALL = COLD.with_name("D2GmsInstallation.java")
LAUNCH = COLD.with_name("GmsHeadlessLauncher.java")
SOCKET = d2.NATIVE_SOCKET
FIXTURE = d2.FIXTURE / "coldstart"
PM = d2.BRIDGE / "package-manager/java/PackageManagerAdapter.java"
APK = PM.with_name("AndroidPackageResolver.java")
CATALOGUE = PM.with_name("GmsBmsCatalogue.java")
BMS = d2.BRIDGE / "package-manager/jni/oh_bundle_mgr_client.cpp"
SOURCE = (COLD, INSTALL, LAUNCH, PM.with_name("BmsInstallationIdentity.java"), *sorted(FIXTURE.glob("*.java")))

MUTANTS = (
    ("CS-OFF", COLD, "if (!GmsD2Feature.enabled()) return connection.begin",
     "if (false) return connection.begin", "off"),
    ("CS-USER", COLD, "|| caller.uid / 200000 != target.owner.uid / 200000", "", "route"),
    ("CS-LOCAL", COLD, "if (!localCaller) return connection.begin",
     "if (false) return connection.begin", "route"),
    ("CS-BINDER-UID", ANDROID, "Binder.getCallingUid() == Process.myUid()", "true", "transport"),
    ("CS-BINDER-PID", ANDROID, "Binder.getCallingPid() == Process.myPid()", "true", "transport"),
    ("CS-BINDER-SCOPE", ANDROID, " && !D2OperationPermission.hasOperationScope()", "", "transport"),
    ("CS-RETRY-GEN", COLD, "return connection.begin(target, deadline, true, true, expected)",
     "return connection.begin(target, deadline, true, true, null)", "route"),
    ("CS-REBIND", COLD, "long until = pending ? earlier(deadline, generation.deadline()) : deadline;",
     "long until = deadline;", "route"),
    ("CS-REBIND-FINISHED", COLD, "boolean pending = !generation.published();", "boolean pending = true;", "route"),
    ("CS-REBIND-EXPIRED", COLD, "boolean pending = !generation.published();",
     "boolean pending = !generation.published() && generation.deadline() - System.nanoTime() > 0;", "expired-rebind"),
    ("CS-REBIND-AMBIENT", COLD, "boolean pending = !generation.published();",
     "boolean pending = localCaller && !generation.published();", "expired-rebind"),
    ("CS-REBIND-LATE-PUBLISH", COLD, "D2UnixSocket.remainingMillis(current.deadline());", "", "expired-rebind"),
    ("CS-REBIND-SOCKET-WINDOW", d2.TRANSPORT, "reply.outcome() == ACCEPTED && !boundPublication ? publicationDeadline() : deadline",
     "reply.outcome() == ACCEPTED ? publicationDeadline() : deadline", "expired-rebind"),
    ("CS-KIND", COLD, "|| (kind != Kind.SERVICE && kind != Kind.PROVIDER)", "", "route"),
    ("CS-PROCESS", COLD, "target = new Target(target.owner, target.component, GMS,",
     "target = new Target(target.owner, target.component, target.process,", "route"),
    ("CS-CAP", COLD, "deadline = earlier(deadline, System.nanoTime() + MAX_WAIT);", "", "route"),
    ("CS-RECHECK", INSTALL, "if (!before.equals(read(caller, ownerUid)))", "if (false)", "install"),
    ("CS-FD-RECHECK", INSTALL, "apks.requireCurrent();", "", "install"),
    ("CS-POSTLAUNCH", COLD, "                    proof.requireCurrent();\n", "", "install"),
    ("CS-V9-SIGNER", PM, "|| !GmsPackageTrust.corePin(target).equals(installed.fingerprint())", "", "v9"),
    ("CS-V9-USER", PM, "|| installed.user() != targetUid / 200000", "", "v9"),
    ("CS-V9-TOKEN", PM, "|| installed.token() == 0\n                || installed.version()", "\n                || installed.version()", "v9"),
    ("CS-CATALOGUE", CATALOGUE, "entry != null && entry.enabled && entry.identity.uid",
     "entry != null && entry.identity.uid", "v9"),
    ("CS-V9-PRIMARY-BUNDLE", BMS, "|| info.appIndex != 0 || info.applicationInfo.uid != info.uid",
     "|| info.applicationInfo.uid != info.uid", "v9-native"),
    ("CS-V9-PRIMARY-APP", BMS, "|| !info.applicationInfo.enabled || info.applicationInfo.appIndex != 0",
     "|| !info.applicationInfo.enabled", "v9-native"),
    ("CS-V9-DISABLED", BMS, "|| !info.applicationInfo.enabled || info.applicationInfo.appIndex != 0",
     "|| info.applicationInfo.appIndex != 0", "v9-native"),
    ("CS-V9-TYPE", BMS, "|| static_cast<int32_t>(info.applicationInfo.bundleType) != androidBundleType",
     "|| false", "v9-native"),
    ("CS-APK-VERSION", APK, "|| apk.getLongVersionCode() != installed.version()", "", "apk"),
    ("CS-APK-SPLIT", APK, "|| !splits.add(apk.getSplitName())",
     "|| (!splits.add(apk.getSplitName()) && false)", "apk"),
    ("CS-APK-SIGNER", APK, "!pin.equals(uniqueSignerDigest(details.getSignatures()))", "false", "apk"),
    ("CS-APK-SIGNER-COUNT", APK, "signers.length != 1", "signers.length == 0", "apk"),
    ("CS-APK-BASE", APK, 'if (!splits.contains(null)) throw new IOException("D2 APK set has no base");',
     'if (false) throw new IOException("D2 APK set has no base");', "apk"),
    ("CS-APK-REQUIRED-SPLITS", APK, "requireColdstartSplits(set.code, base, splitApks);", "", "required-splits"),
    ("CS-FD-PARENT", APK, "!OsConstants.S_ISDIR(stat.st_mode) || !installerControlled(stat)",
     "!OsConstants.S_ISDIR(stat.st_mode)", "fds"),
    ("CS-FD-MEMBER", APK, "!OsConstants.S_ISREG(stat.st_mode) || !installerControlled(stat)",
     "!OsConstants.S_ISREG(stat.st_mode)", "fds"),
    ("CS-FD-INSTALLER", APK, "private static final int INSTALLS_UID = 3060;",
     "private static final int INSTALLS_UID = 1000;", "fds"),
    ("CS-FD-SNAPSHOT", APK, "members.isEmpty() || !observed.equals(snapshot())", "members.isEmpty()", "fds"),
    ("CS-FD-OPEN-IDENTITY", APK, "!entry.getValue().equals(new FileStamp(Os.fstat(fd)))", "false", "fds"),
    ("CS-FD-CURRENT", APK, "!observed.get(entry.getKey()).equals(",
     "false && !observed.get(entry.getKey()).equals(", "fds"),
    ("CS-NO-LAUNCHER", LAUNCH, "-> LaunchResult.UNAVAILABLE", "-> LaunchResult.STARTED", "cooldown"),
    ("CS-COOLDOWN", COLD, "now - flight.completed >= COOLDOWN", "now - flight.completed >= 0", "cooldown"),
    ("CS-DEDUP-KEY", COLD, "new Key(caller.uid, target.owner.packageName, target.owner.uid, target.process)",
     "new Key(0, target.owner.packageName, target.owner.uid, target.process)", "caller-key"),
    ("CS-COOLDOWN-ENTRY", COLD, "if (prior != null && !expired(prior, clock.getAsLong()))",
     "if (false)", "caller-key"),
    ("CS-NO-JOIN", COLD, "                        wait(waitMillis);",
     '                        if (waitMillis > 0) throw new IOException("no join");\n                        wait(waitMillis);', "join"),
    ("CS-PUBLISH-BEFORE-CLOSE", COLD,
     "                    proof.requireCurrent();\n                }\n            }\n            cleaned = true;\n"
     "            if (!unavailable) result = checked;",
     "                    proof.requireCurrent();\n                    result = checked;\n                }\n            }\n"
     "            cleaned = true;", "close-error"),
    ("CS-PUBLISH-AFTER-DEADLINE", COLD,
     "deadline - System.nanoTime() > 0 && !Thread.currentThread().isInterrupted()", "true", "close-expired"),
    ("CS-UNAVAILABLE-IGNORE-CLOSE", COLD, "flight.unavailable = unavailable && cleaned && inTime;",
     "flight.unavailable = unavailable && inTime;", "unavailable-close-error"),
    ("CS-UNAVAILABLE-IGNORE-DEADLINE", COLD, "flight.unavailable = unavailable && cleaned && inTime;",
     "flight.unavailable = unavailable && cleaned;", "unavailable-close-expired"),
    ("CS-UNAVAILABLE-DROP-COOLDOWN", COLD, "flight.unavailable = unavailable && cleaned && inTime;",
     "flight.unavailable = unavailable && cleaned && inTime;\n"
     "                    if (flight.unavailable) {\n"
     "                        flights.remove(key, flight);\n"
     "                        cooling.remove(key.endpoint(), flight);\n"
     "                    }", "unavailable-clean"),
    ("CS-UNAVAILABLE-RESELECT", COLD, "if (!current.entered) continue;",
     "if (!current.entered || current.unavailable) continue;", "unavailable-cooled-join"),
    ("CS-NO-TAKEOVER", COLD, "                    flight.running = false;\n                    flights.remove(key, flight);",
     "                    flight.running = false;", "takeover"),
    ("CS-OFFLINE", SOCKET, "error == ECONNREFUSED || error == ENOENT", "error == ECONNREFUSED", "errno"),
    ("CS-ACCESS", SOCKET, "error == ECONNREFUSED || error == ENOENT",
     "error == ECONNREFUSED || error == ENOENT || error == EACCES", "errno"),
    ("CS-LEGACY-JNI", d2.UNIX_SOCKET, "catch (UnsatisfiedLinkError unavailable)",
     "catch (NoClassDefFoundError unavailable)", "legacy-jni"),
)

# Inject the kernel connect error while retaining Open(), Configure(), descriptor
# cleanup, both JNI symbols and the Java exception handling under test.
CONNECT = """
    struct Fault { const char* name; int error; };
    for (const Fault& fault : {Fault{"/ENOENT", ENOENT}, Fault{"/ECONNREFUSED", ECONNREFUSED},
            Fault{"/EACCES", EACCES}, Fault{"/EPERM", EPERM}, Fault{"/ETIMEDOUT", ETIMEDOUT},
            Fault{"/EINVAL", EINVAL}, Fault{"/EAGAIN", EAGAIN}, Fault{"/ENETUNREACH", ENETUNREACH},
            Fault{"/ECONNRESET", ECONNRESET}}) {
        if (strcmp(reinterpret_cast<const sockaddr_un*>(address)->sun_path, fault.name) == 0) {
            errno = fault.error;
            return false;
        }
    }
"""


def native_identity(root, compiler, source):
    start = source.index("    if (mgr->GetBundleInfoV9(bundle, flags, info, user)", source.index("::getD2Installation("))
    end = source.index(') {\n        return "";', start)
    body = source[start + len("    if ("):end].replace("mgr->GetBundleInfoV9(bundle, flags, info, user)", "reply")
    code = root / "v9_identity.cpp"
    code.write_text((FIXTURE / "v9_identity.cpp.in").read_text().replace("PRODUCTION_V9", body))
    binary = root / "v9_identity"
    d2.invoke([compiler, "-std=c++17", "-Wall", "-Wextra", "-Werror", code, "-o", binary])
    result = subprocess.run([binary], text=True, capture_output=True, timeout=15)
    if result.returncode == 1 and result.stderr.startswith("V9_ASSERT "):
        raise d2.TestedAssertion(result.stderr)
    result.check_returncode()
    print(result.stdout, end="", flush=True)


def run(jdk, compiler, cases, changes=None):
    changes = changes or {}
    with tempfile.TemporaryDirectory(prefix="d2-coldstart-") as temp, d2.socket_workspace() as socket_dir:
        root = Path(temp)
        sockets = Path(socket_dir or temp)
        if "v9-native" in cases:
            native_identity(root, compiler, changes.get(BMS, BMS.read_text()))
            cases = tuple(case for case in cases if case != "v9-native")
        for off in (True, False):
            selected = [case for case in cases if (case == "off") == off]
            if not selected:
                continue
            work = root / ("off" if off else "on")
            work.mkdir()
            sources = dict(changes)
            if not off:
                feature = d2.FEATURE.read_text()
                disabled = 'public static boolean enabled() {\n        return android.os.SystemProperties.getBoolean("persist.oh.adapter.gms_d2", false);\n    }'
                if feature.count(disabled) != 1:
                    raise RuntimeError("default-OFF feature source changed")
                sources[d2.FEATURE] = feature.replace(disabled, 'public static boolean enabled() {\n        return true;\n    }', 1)
            # Compile the production Java decision with a substitute for the BMS read.
            pm = sources.get(PM, PM.read_text())
            start = pm.index("    public static D2Installation d2ReadGmsColdstartTarget(")
            end = pm.index("    private static native String nativeGetD2PermissionPackages", start)
            wrapper = FIXTURE / "PackageManagerAdapter.java"
            catalogue = sources.get(CATALOGUE, CATALOGUE.read_text())
            entry_start = catalogue.index("    static final class Entry {")
            entry_end = catalogue.index("    private final Map", entry_start)
            proof_start = catalogue.index("    boolean verifiedEnabledInstallation(")
            proof_end = catalogue.index("    List<Entry> all()", proof_start)
            sources[wrapper] = wrapper.read_text().replace("    // PRODUCTION_V9\n", pm[start:end].replace(
                "android.app.ActivityThread.currentPackageName()", "callerName")).replace(
                "// PRODUCTION_CATALOGUE_ENTRY", catalogue[entry_start:entry_end]).replace(
                "// PRODUCTION_CATALOGUE_PROOF", catalogue[proof_start:proof_end])
            # Run the real per-member predicates and DER digest on synthetic manifests/certificates.
            apk = sources.get(APK, APK.read_text())
            start = apk.index("                if (!installed.bundle().equals(apk.getPackageName())")
            end = apk.index("                int minimum =", start)
            identity = apk[start:end]
            start = apk.index("                if (details == null || !pin.equals" if APK not in changes
                              else "                if (details == null || ", end)
            end = apk.index('                    throw new IOException("D2 APK signer not pinned");', start)
            signer = apk[start:apk.index("\n                }", end) + len("\n                }")]
            start = apk.index("    private static String uniqueSignerDigest(")
            end = apk.index("    public static final class D2ApkSet", start)
            fd_end = apk.index("    /**\n     * bmsFingerprint:", end)
            open_start = apk.index("    public static D2ApkSet d2OpenColdstartApks(")
            split_start = apk.index("    private static boolean hasRequiredSplitTypes(PackageLite lite, ApkLite base)")
            split_end = apk.index("    /**", split_start)
            open_apks = apk[open_start:start].replace("public static D2ApkSet d2OpenColdstartApks(",
                                                      "private static D2ApkSet openColdstartApks(")
            base_check = next(line.strip() for line in apk.splitlines()
                              if 'throw new IOException("D2 APK set has no base");' in line)
            wrapper = FIXTURE / "AndroidPackageResolver.java"
            sources[wrapper] = wrapper.read_text().replace("// PRODUCTION_APK_CHECKS", identity + signer).replace(
                "// PRODUCTION_SIGNER_DIGEST", apk[start:end]).replace(
                "// PRODUCTION_COLD_APKS", open_apks + apk[split_start:split_end]).replace(
                "// PRODUCTION_FD_SET", apk[end:fd_end]).replace("// PRODUCTION_BASE_CHECK", base_check)
            sources[INSTALL] = sources.get(INSTALL, INSTALL.read_text()).replace(
                "AndroidPackageResolver.D2ApkSet apks", "AndroidPackageResolver.FixtureApks apks")
            android = sources.get(ANDROID, ANDROID.read_text())
            policy_start = android.index("    private static boolean localColdstartCaller()")
            policy_end = android.index("    private D2ReconnectingBinding.Pending<IBinder> beginSocket", policy_start)
            launcher_start = android.index("    private static final class Coldstart")
            launcher_end = android.index("    private final Map", launcher_start)
            wrapper = FIXTURE / "TransportPolicy.java"
            sources[wrapper] = wrapper.read_text().replace("// PRODUCTION_POLICY", android[policy_start:policy_end]).replace(
                "// PRODUCTION_LAUNCHER", android[launcher_start:launcher_end])
            if "expired-rebind" in selected:
                transport = sources.get(d2.TRANSPORT, d2.TRANSPORT.read_text())
                gate = 'getCallerClass(),\n                "adapter.activity.D2AndroidHandleTransport"))'
                assert transport.count(gate) == 1
                sources[d2.TRANSPORT] = transport.replace(
                    gate, gate.replace("D2AndroidHandleTransport", "ColdstartTest"), 1)
            java = d2.java_module(work, jdk, sources, extra=SOURCE)
            if any(case in selected for case in ("errno", "legacy-jni", "expired-rebind")):
                native = sources.get(SOCKET, SOCKET.read_text())
                before = "    if (connect(fd, address, size) == 0) return true;"
                if native.count(before) != 1:
                    raise RuntimeError("kernel connect fault anchor drift")
                sources[SOCKET] = native.replace(before, CONNECT + before, 1)
                module = d2.native_module(work, jdk, compiler, sources)
                java.append(f"-Dd2.toy.native={module}")
            for case in selected:
                command = list(java)
                if case == "legacy-jni":
                    legacy = work / "legacy"
                    legacy.mkdir()
                    old = dict(sources)
                    old[SOCKET] = old[SOCKET].replace("Java_adapter_activity_D2UnixSocket_openReportingUnavailable",
                                                       "unused_test_symbol")
                    command[-1] = f"-Dd2.toy.native={d2.native_module(legacy, jdk, compiler, old)}"
                args = [d2.socket_address(sockets)] if case == "expired-rebind" else []
                print(d2.invoke([*command, f"-Djava.io.tmpdir={work}", "adapter.activity.ColdstartTest", case, *args],
                                assertion=True), end="", flush=True)


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selftest-mutations", action="store_true")
    args = parser.parse_args()
    if args.selftest_mutations:
        if mutanchors is None:
            parser.error("mutanchors is required for --selftest-mutations")
        for name, path, before, _, _ in MUTANTS:
            mutanchors.check(name, path.read_text(), before)
        mutanchors.done(len(MUTANTS))
    jdk = hostreq.jdk_bin(__file__)
    compiler = shutil.which(os.environ.get("CXX", "c++"))
    if compiler is None:
        raise RuntimeError("C++ compiler required for cold-start host contract")
    print(f"HOST {d2.platform.node()} {d2.OS} {d2.platform.machine()} {jdk} {compiler} "
          f"umask=077 python={d2.platform.python_version()} slot={os.getenv('HOST_TEST_SLOT', '')} "
          f"run={os.getenv('HOST_SLOT_RUN', '')}", flush=True)
    cases = ("off", "route", "expired-rebind", "install", "v9", "v9-native", "apk", "required-splits",
             "fds", "transport", "cooldown", "caller-key", "join", "takeover", "close-error", "close-expired",
             "unavailable-clean", "unavailable-close-error", "unavailable-close-expired", "unavailable-cooled-join",
             "errno", "legacy-jni")
    run(jdk, compiler, cases)
    if not args.selftest_mutations:
        return 0
    killed = 0
    for name, path, before, after, case in MUTANTS:
        try:
            run(jdk, compiler, (case,), {path: path.read_text().replace(before, after, 1)})
        except d2.TestedAssertion as failure:
            print(f"{name} KILLED {failure}", flush=True)
            killed += 1
        else:
            print(f"{name} SURVIVED", flush=True)
    print(f"MUTANTS {killed}/{len(MUTANTS)} KILLED", flush=True)
    return int(killed != len(MUTANTS))


if __name__ == "__main__":
    raise SystemExit(main())
