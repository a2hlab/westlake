#!/usr/bin/env python3
# host-suite: darwin-safe
"""Exercise M4-03E through the Gmail D2 Service handshake and production AMS registration."""
import argparse
import os
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import host_p27_m403e_foreign_uid_and_dynamic_reg_test as base
try:
    import mutanchors
except ImportError:
    mutanchors = None
from m403e import service_cases, service_fixtures

DYNAMIC, PM = base.DYNAMIC, base.PM
PATHS = tuple(dict.fromkeys((PM, DYNAMIC, *base.WHOLE.values(), *service_fixtures.FILES)))
MUTANTS = (
    # Exercise the raw foreign-UID path even though ordinary callers now route through the filtered lookup.
    ("M3E1", PM, (("if (GmsPackageQueries.isCorePackage(owner)) {\n            if (shared == null) {",
                   "if (true) {\n            if (shared == null) {"),
     (base.CORE_ONLY, ""),
     (" || !GmsPackageTrust.signedCore(owner, session.identity.uid)", "")), "ordinary"),
    ("M3E8", DYNAMIC, ((
        '|| (!"com.google.android.gms".equals(owner) && !"com.google.android.gsf".equals(owner))', ""),),
     "vending-scope"),
    ("M3E9", DYNAMIC, (("if (!sameUid && peer == null) throw scopeDenied();",
                        "if (!sameUid) throw scopeDenied();"),), "scoped-registration"),
    ("M3E10", PM, (("uid != callingUid || !D2OperationPermission.hasOperationScope()",
                   "!D2OperationPermission.hasOperationScope()"),), "scoped-lookup"),
    ("M3E10-SCOPE", PM, (("uid != callingUid || !D2OperationPermission.hasOperationScope()",
                         "uid != callingUid"),), "unscoped-lookup"),
    ("M3E11", DYNAMIC, (("|| !(receiver instanceof IIntentReceiver.Stub) || receiver.asBinder() != receiver",
                        "|| receiver.asBinder() != receiver"),), "wrapped-receiver"),
    ("M3E11-BINDER", DYNAMIC, (("|| receiver.asBinder() != receiver", ""),), "split-binder"),
    ("M3E12", DYNAMIC, (("peer != null && GmsPackageTrust.signedCore(owner, session.identity.uid)",
                        "peer != null"),), "bad-registration-signer"),
    ("M3E13", DYNAMIC, (('AdapterLog.w("OH_D2Dynamic", "UNKNOWN scoped receiver owner");', ""),),
     "unknown-registration-owner"),
    ("E2-EXIT", PM, ((" || (peer != null && !peer.isCurrent())", ""),), "peer-exit-query"),
    ("E2-UPDATE-ADD", DYNAMIC, (("if (peer != null && !currentRegistrationPeer(session, peer)) throw scopeDenied();", ""),),
     "peer-update-add"),
    ("E2-CATALOGUE", PM, (("if (peer != null && !peer.matchesCatalogue(catalogue.get(peer.installation.bundle()))) return null;", ""),),
     "catalogue-drift"),
    ("D2-SERVICE-DROP-CALLER", service_fixtures.REMOTE, ((
        "return new D2BinderSession(connection.binder, cleanup, caller, authorized.owner.packageName);",
        "return new D2BinderSession(connection.binder, cleanup, null, authorized.owner.packageName, caller::validate);"),), "scoped-lookup"),
    ("D2-SERVICE-CONSTRUCTOR", service_fixtures.BINDER, ((
        "this(root, unbind, caller.operationCaller(), targetPackage, caller::validate);",
        "this(root, unbind, null, targetPackage, caller::validate);"),), "scoped-lookup"),
    ("D2-SERVICE-ACCEPT-ACK", service_fixtures.ACT + "D2SocketTransport.java", ((
        "socket.sendHandshake(new D2Frame(D2Frame.HELLO_ACK, 0, 0, 0, BIND_ACCEPTED), deadline);",
        "socket.sendHandshake(new D2Frame(D2Frame.HELLO_ACK, 0, 0, 0, NULL_BINDING), deadline);"),), "scoped-lookup"),
    ("AMS-PUBLICATION", service_fixtures.AMS, ((
        "if(d2Dynamic)adapter.broadcast.D2DynamicBroadcasts.prepare();", ""),), "delivery"),
    ("AMS-DYNAMIC-SEND", service_fixtures.AMS, ((
        "adapter.broadcast.D2DynamicBroadcasts.send(intent,resolvedType,permissions,deniedPermissions,deniedPackages,userId);",
        ""),), "delivery"),
    ("AMS-EMPTY-FILTER", service_fixtures.AMS, (("filter == null || filter.countActions() == 0", "filter == null"),),
     "empty-filter"),
    ("AMS-CES-FAILURE", service_fixtures.AMS, ((
        'if (result != 0) {\n            AdapterLog.e(TAG, "registerReceiver: CES subscription failed, result=" + result);',
        'if (false) {\n            AdapterLog.e(TAG, "registerReceiver: CES subscription failed, result=" + result);'),),
     "failed-ces-subscribe"),
    ("DYNAMIC-FILTER", DYNAMIC, ((
        'if(e.filter.match(intent.getAction(),intent.getType(),intent.getScheme(),intent.getData(),intent.getCategories(),"D2Dynamic")<0)continue;',
        ""),), "delivery"),
    ("E3-VISIBILITY-RECHECK", PM, ((
        "            if (!GmsM403Flags.visibility()) return null;\n            return packages.toArray(new String[0]);",
        "            return packages.toArray(new String[0]);"),), "visibility-revoked"),
)


def sources(tree):
    texts = {path: (tree / path).read_text() for path in PATHS}
    # Historical --before-r3 trees have the previous transport and no cold-start sources.
    if "D2GmsColdstart" in texts[service_fixtures.WHOLE["adapter.activity.D2AndroidHandleTransport"]]:
        texts.update({path: (tree / path).read_text() for path in service_fixtures.COLDSTART.values()})
    return texts


def with_requester_manifest(files, peer_source):
    signature = "private static PackageParser.Package verifiedRequester("
    if signature not in peer_source:
        return files  # Historical --before-r3 sources predate this dependency.

    def replace_fixture(name, before, after):
        if files[name].count(before) != 1:
            raise ValueError(f"requester manifest fixture anchor is not unique: {name}")
        files[name] = files[name].replace(before, after, 1)

    replace_fixture(
        "android.content.pm.PackageParser",
        "public static class Package {",
        """public static class Package {
        public final java.util.List<String> requestedPermissions = new java.util.ArrayList<>();
        public String fixtureSigner;
        """,
    )
    replace_fixture(
        "adapter.packagemanager.AndroidPackageResolver",
        "return adapter.activity.DispatchProbe.manifest(installed);",
        """if (installed != null && ServiceProbe.GMS.equals(installed.bundle())) {
                var manifest = ServiceProbe.GMS.equals(android.app.ActivityThread.currentPackageName())
                        ? adapter.activity.DispatchProbe.manifest(installed)
                        : new android.content.pm.PackageParser.Package();
                manifest.fixtureSigner = ServiceProbe.GMS_SIGNER;
                return manifest;
            }
            if (installed != null && ServiceProbe.GMAIL.equals(installed.bundle())
                    && installed.uid() == ServiceProbe.GMAIL_UID) {
                var manifest = new android.content.pm.PackageParser.Package();
                manifest.requestedPermissions.add("test.permission.BIND");
                manifest.fixtureSigner = ServiceProbe.CORE;
                return manifest;
            }
            return adapter.activity.DispatchProbe.manifest(installed);""",
    )
    replace_fixture(
        "adapter.activity.D2PeerIdentity",
        'throw new AssertionError("no APK fallback");',
        """if (apk.fixtureSigner == null) throw new AssertionError("no APK fallback");
                return apk.fixtureSigner;""",
    )
    peer = files["adapter.activity.D2PeerIdentity"].rstrip()
    files["adapter.activity.D2PeerIdentity"] = peer[:-1] + base.method(peer_source, signature) + "\n}"
    return files


def exercise(jdk, directory, texts, json_sources, scenarios):
    directory.mkdir()
    files = with_requester_manifest(
        service_cases.configure(base.fixture_sources(texts), texts, DYNAMIC),
        texts[service_fixtures.PEER],
    )
    for name, source in files.items():
        path = directory / (name.replace(".", "/") + ".java")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source)
    cls = directory / "classes"
    compiled = base.run(directory, "javac", [jdk / "javac", "-d", cls, *sorted(directory.rglob("*.java")), *json_sources])
    if compiled.returncode:
        raise RuntimeError(compiled.stderr.decode(errors="replace"))
    return {case: base.run(directory, case, [jdk / "java", "-cp", cls, "adapter.packagemanager.ServiceProbe", case])
            for case in scenarios}


def require_outcome(case, result, negative=False):
    if negative:
        if result.returncode == 10 and result.stderr.startswith(f"BEHAVIOR_FAIL {case}: ".encode()):
            print(result.stderr.decode().strip(), flush=True)
            return
    elif result.returncode == 0 and result.stdout.strip() == f"PASS {case}".encode():
        print(result.stdout.decode().strip(), flush=True)
        return
    raise RuntimeError(f"{case} rc={result.returncode}: {result.stdout!r} {result.stderr!r}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, default=base.ROOT)
    parser.add_argument("--before-r3", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--selftest-mutations", action="store_true")
    args = parser.parse_args()
    texts = sources(args.source_root)
    if mutanchors is not None and mutanchors.only():
        for name, path, edits, _ in MUTANTS:
            for old, _ in edits:
                mutanchors.check(name, texts[path], old)
        mutanchors.done(sum(len(edits) for _, _, edits, _ in MUTANTS))
    jdk = base.hostreq.jdk_bin(__file__)
    aosp = Path(os.environ.get("AOSP_ROOT", "~/aosp"))
    json_sources = sorted((aosp / "libcore/json/src/main/java/org/json").glob("*.java"))
    if len(json_sources) != 6:
        base.hostreq.skip(Path(__file__).name, "AOSP 17 libcore JSON sources required")

    output = args.out.resolve() if args.out else Path(tempfile.mkdtemp(prefix="m403e-gmail-"))
    output.mkdir(parents=True, exist_ok=True)
    for case, result in exercise(jdk, output / "head", texts, json_sources, service_cases.SCENARIOS).items():
        require_outcome(case, result)
    if args.before_r3:
        case = "visibility-revoked"
        old_sources = sources(args.before_r3)
        result = exercise(jdk, output / "before-r3", old_sources, json_sources, (case,))[case]
        require_outcome(case, result, negative=True)
        expect = b"packages returned after visibility revocation: [com.google.android.gm]"
        if expect not in result.stderr:
            raise RuntimeError("r2 did not reproduce the named visibility regression")

    if args.selftest_mutations:
        for ident, path, edits, case in MUTANTS:
            mutated = texts[path]
            for old, new in edits:
                if mutated.count(old) != 1:
                    raise ValueError(f"{ident}: mutation anchor is not unique")
                mutated = mutated.replace(old, new, 1)
            result = exercise(jdk, output / ident, {**texts, path: mutated}, json_sources, (case,))[case]
            require_outcome(case, result, negative=True)
            print(f"{ident} KILLED {case}", flush=True)
        print(f"M403E Gmail Service mutants {len(MUTANTS)}/{len(MUTANTS)}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
