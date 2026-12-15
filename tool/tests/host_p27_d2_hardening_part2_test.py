#!/usr/bin/env python3
# host-suite: darwin-safe
# host-suite: covers src/framework/app-bridge/activity/java/* src/framework/app-bridge/contentprovider/java/* src/framework/app-bridge/package-manager/java/*
"""Run the six Part2 controls through current adapter code and exact assertion mutants."""
import argparse
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq
import host_p27_delta_pr3_test as delta
try:
    import mutanchors
except ImportError:
    mutanchors = None

ROOT = delta.ROOT
FIXTURE = ROOT / "tool/tests/gms_d2/part2"
AMS = delta.A + "ActivityManagerAdapter.java"
PEER = delta.A + "D2PeerIdentity.java"
OBSERVER = delta.C + "D2ObserverRuntime.java"
REGISTRY = delta.C + "ContentProviderRegistry.java"
PROVIDER = delta.C + "GmsProviderRuntime.java"
HANDLES = delta.A + "D2AndroidHandleTransport.java"
SESSION = delta.A + "D2BinderSession.java"
PM = delta.P + "PackageManagerAdapter.java"
QUERIES = delta.P + "GmsPackageQueries.java"
PERMISSION = delta.P + "PermissionManagerAdapter.java"
MAPPINGS = delta.P + "PermissionMapper.java"
USERS = delta.P + "UserQueryPolicy.java"


@dataclass(frozen=True)
class Mutant:
    name: str
    path: str
    before: str
    after: str
    case: str
    marker: str


SELF_ENTRY = 'if (adapter.core.GmsM403Flags.content()) {\n            if (uid == android.os.Process.myUid()'
MARK_ENTRY = 'adapter.core.GmsM403Runtime.markProvidersUsed();\n            try {\n                owner = adapter.packagemanager.GmsProviderDirectory.resolve(authority);'
MUTANTS = (
    Mutant("M-21a", OBSERVER,
           'throw new SecurityException("Settings observer owner evidence unavailable", incomplete);\n                owner = null;',
           'throw new SecurityException("Settings observer owner evidence unavailable", incomplete);\n                throw incomplete;',
           "P-21a", "P-21a-local-settings-registered"),
    Mutant("M-21b", OBSERVER, 'if ("settings".equals(uri.getAuthority())) {',
           'if (uri.getAuthority() != null) {', "N-21a", "N-21a-unverified-gms-rejected"),
    Mutant("M-22a", AMS, SELF_ENTRY,
           'if (adapter.core.GmsM403Flags.content()) {\n'
           '            if (android.app.AppOpsManager.permissionToOpCode(permission) != android.app.AppOpsManager.OP_NONE) return -1;\n'
           '            if (uid == android.os.Process.myUid()',
           "P-22a", "P-22a-granted-self-camera"),
    Mutant("M-22b", AMS, '(pid == android.os.Process.myPid() || pid == -1)',
           '(pid == android.os.Process.myPid())', "P-22b", "P-22b-granted-self-uid-only"),
    Mutant("M-22c-remote", AMS, 'if (remoteD2Check) {\n            return D2OperationPermission',
           'if (remoteD2Check) {\n            if (pid == -1 && uid == android.os.Process.myUid()) return 0;\n'
           '            return D2OperationPermission',
           "N-22b", "N-22b-remote-self-sentinel-rejected"),
    Mutant("M-22c-oh", AMS, 'verifyOhPermission(uid,own.packageName,value)!=0',
           'verifyOhPermission(uid,own.packageName,value)==-1', "N-22a", "N-22a-camera-oh--2"),
    Mutant("M-23a", PEER, 'hasOhMapping ? verifiedRequester(proof, permission) != null',
           'hasOhMapping ? true', "N-23a", "N-23a-exact-manifest-decision"),
    Mutant("M-23b", PEER, '\n                || !proof.signerDigest().equals(signer(caller.fingerprint(), requestingApk))',
           '', "N-23b", "N-23b-exact-manifest-decision"),
    Mutant("M-24a", REGISTRY, 'owner.identity.uid != external.uid() && !authorized',
           'false', "N-24a", "N-24a-unauthorized-no-lease"),
    Mutant("M-24b", PROVIDER, 'if (token == null || !allowsUser(user, android.os.UserHandle.getUserId(Process.myUid()))) return false;',
           'if (true) return false;', "P-24a", "P-24a-all-150-bindings-closed"),
    Mutant("M-24c", REGISTRY, MARK_ENTRY,
           'try {\n                owner = adapter.packagemanager.GmsProviderDirectory.resolve(authority);\n'
           '                adapter.core.GmsM403Runtime.markProvidersUsed();',
           "P-24b", "P-24b-mark-precedes-resolution"),
    Mutant("M-25a", PROVIDER, 'if (peer.uid != session.identity.uid) resolved.requireEnabledCurrent();',
           '', "N-25a", "N-25a-disabled-old-channel-not-dispatched-and-closed"),
    Mutant("M-26a", QUERIES, 'if (!AndroidPackageResolver.isSystemPartition(apk)) return Process.INVALID_UID;',
           '', "N-26a", "N-26a-ordinary-matches-no-system"),
    Mutant("M-26c", PM, 'GmsPackageQueries.peerUid(packageName, flags, targetUser, route)',
           'GmsPackageQueries.peerUid(packageName, flags, userId, route)',
           "P-26-user0", "P-26-user0-system-alias-admitted"),
    Mutant("M-26b", QUERIES, 'if (!AndroidPackageResolver.isSystemPartition(apk)) return Process.INVALID_UID;',
           'return Process.INVALID_UID;', "P-26b", "P-26b-visible-system-uid"),
)
CASES = (
    "P-21a", "P-21b", "N-21a", "P-22a", "P-22b", "N-22a", "N-22b",
    "P-23a", "N-23a", "N-23b", "N-23c", "N-24a", "N-24b", "P-24a", "P-24b",
    "P-25a", "N-25a", "N-26a", "P-26a", "P-26b", "N-26-user", "P-26-user0",
)


def fixture_sources(text):
    out = delta.sources(text)
    ams = text[AMS]
    remove = "".join(delta.method(ams, "    public void " + method)
                     for method in ("removeContentProviderExternal(", "removeContentProviderExternalAsUser("))
    out["adapter.activity.ProviderEntryProbe"] = out["adapter.activity.ProviderEntryProbe"][:-1] + remove + "}"
    out["adapter.packagemanager.UidPermissionProbe"] = (
        "package adapter.packagemanager; public class UidPermissionProbe {"
        + delta.method(text[PERMISSION], "    public int checkUidPermission(").replace(
            "adapter.activity.ActivityManagerAdapter.getInstance()", "new adapter.activity.PermissionEntryProbe()")
        + "}"
    )
    out["adapter.packagemanager.Part2Mappings"] = text[MAPPINGS].replace(
        "public class PermissionMapper", "public class Part2Mappings")
    # Grant the protected fixture capability only through its exact request and fake OH authority.
    out["adapter.packagemanager.PermissionMapper"] = """package adapter.packagemanager;
    public class PermissionMapper {
        public static boolean isPseudo(String s){return Part2Mappings.isPseudo(s);}
        public static String[] mapToOHAll(String s){
            if ("android.permission.ACCESS_CONTENT_PROVIDERS_EXTERNALLY".equals(s)) return new String[]{"fixture.external"};
            return Part2Mappings.mapToOHAll(s);
        }
    }
    """
    stub_users = ('static final Users sUsers=new Users();static class Users {boolean admitPackageQuery(long f,int u,String n)'
                  '{return u==android.os.UserHandle.getCallingUserId();}int canonicalUserId(int u){return u;}}')
    pm = out["adapter.packagemanager.PackageManagerAdapter"]
    if pm.count(stub_users) != 1:
        raise ValueError("Part2 fixture: delta Users stub not found exactly once")
    # Production UserQueryPolicy (USER_SYSTEM alias -> caller's user when user 0 is absent, as on OH).
    out["adapter.packagemanager.PackageManagerAdapter"] = pm.replace(stub_users,
        'static final UserQueryPolicy sUsers=new UserQueryPolicy(new UserQueryPolicy.Host(){'
        'public int callingUid(){return android.os.Binder.getCallingUid();}'
        'public boolean userExists(int u){return u==android.os.UserHandle.getUserId(android.os.Process.myUid());}'
        'public boolean hasPermission(String p){return false;}});')
    out["adapter.packagemanager.UserQueryPolicy"] = text[USERS]
    out["android.app.AppOpsManager"] = out["android.app.AppOpsManager"].replace(
        '"camera".equals(p)', '"android.permission.CAMERA".equals(p)')
    out["android.net.Uri"] = out["android.net.Uri"].replace(
        "public String getAuthority()", "public static Uri parse(String s){return new Uri(java.net.URI.create(s).getAuthority());}public String getAuthority()")
    out["adapter.packagemanager.AndroidPackageResolver"] = out["adapter.packagemanager.AndroidPackageResolver"].replace(
        'ownSettingsAbsent&&"settings".equals(a)', "ownSettingsAbsent")
    directory = out["adapter.packagemanager.GmsProviderDirectory"]
    directory = directory.replace(
        'if(selected==null)throw new SecurityException();selected.requireEnabledCurrent();return selected;',
        'Resolved r=resolve(s);if(r==null)throw new SecurityException();r.requireEnabledCurrent();return r;')
    directory = directory.replace(
        "public void requireEnabledCurrent(){", 'public void requireEnabledCurrent(){if(!enabled)throw new IllegalStateException("fixture-provider-disabled");')
    out["adapter.packagemanager.GmsProviderDirectory"] = directory
    runtime = out["adapter.core.GmsM403Runtime"].replace(
        "public static void markProvidersUsed(){}public static boolean providersWereUsed(){return true;}",
        "public static boolean providersUsed;public static void markProvidersUsed(){providersUsed=true;}"
        "public static boolean providersWereUsed(){return providersUsed;}")
    runtime = runtime.replace("public static Runnable onOpen;",
                              "public static java.util.function.Supplier<D2HandleTransport.Binding<android.os.IBinder>> openBinding;public static Runnable onOpen;").replace(
        "if(onOpen!=null)onOpen.run();", "if(onOpen!=null)onOpen.run();if(openBinding!=null)return openBinding.get();")
    runtime = runtime.replace("java.util.function.Supplier<D2HandleTransport.", "java.util.function.Supplier<adapter.activity.D2HandleTransport.")
    out["adapter.core.GmsM403Runtime"] = runtime
    peer = out["adapter.activity.PeerPermissionProbe"][:-1] + """
    private static boolean manifestAvailable = true;
    private static int nativePermissionState(int token,String mapped) {
        return token == 1 && "ohos.permission.RUNNING_LOCK".equals(mapped) ? 0 : -1;
    }
    public static D2OperationPermission.Decision mapped(String name,boolean mismatch,boolean available) {
        manifestAvailable=available;
        return decide(new Proof(new D2Installation(9,1,"own",CERT),mismatch?DEFINER_CERT:CERT),name,null,null);
    }
    """ + delta.method(text[PEER], "    private static Decision decide(") + "}"
    peer = peer.replace("var p=new PackageParser.Package();p.requestedPermissions.add(\"p\");",
                        "if(!manifestAvailable)return null;var p=new PackageParser.Package();"
                        "p.requestedPermissions.addAll(List.of(\"p\",\"android.permission.WAKE_LOCK\"));")
    out["adapter.activity.PeerPermissionProbe"] = peer.replace("import android.content.pm.*;",
        "import android.content.pm.*;import adapter.activity.D2OperationPermission.Decision;import adapter.packagemanager.PermissionMapper;")
    out["android.os.IBinder"] = """package android.os; public interface IBinder {
        int FLAG_ONEWAY=1;
        default boolean transact(int code, Parcel data, Parcel reply, int flags) throws RemoteException {return false;}
    }"""
    out["android.os.Binder"] = out["android.os.Binder"][:-1] + """
    public static long clearCallingIdentity(){long old=((long)uid<<32)|pid;uid=Process.myUid();pid=Process.myPid();return old;}
    public static void restoreCallingIdentity(long old){uid=(int)(old>>>32);pid=(int)(old&0x3fffffff);}
    public static long clearCallingWorkSource(){return 0;}
    public static void restoreCallingWorkSource(long old){}
    public static int getThreadStrictModePolicy(){return 0;}
    public static void setThreadStrictModePolicy(int mask){}
    }"""
    out["adapter.activity.D2Channel"] = """package adapter.activity;
    final class D2Channel {
        interface Dispatcher {
            void attached(D2Channel channel) throws java.io.IOException;
            void transact(D2Channel channel,D2ServiceRouter.Peer peer,D2Frame frame) throws java.io.IOException;
            void receiving(D2Frame frame) throws java.io.IOException;
            default Dispatcher receiptOwner(){return this;}
            void release(byte[] payload) throws java.io.IOException;
            void close();
        }
        private final Dispatcher receiver;
        private boolean live=true;
        D2Channel(){this(null);}
        D2Channel(Dispatcher receiver){this.receiver=receiver;}
        record Receipt(Object target){
            boolean isCurrent(D2Channel connection){return connection.isAlive();}
            boolean matchesTarget(){return true;}
            void retire(){}
        }
        Receipt claimInbound(Dispatcher session,D2ServiceRouter.Peer peer,D2Frame frame,Object target) {
            return new Receipt(target);
        }
        boolean isAlive(){return live;}
        <T> T checkAuthority(java.util.concurrent.Callable<T> action) throws java.io.IOException {
            if(!live)throw new java.io.IOException("already closed");
            try{return action.call();}catch(RuntimeException|java.io.IOException e){throw e;}
            catch(Exception e){throw new java.io.IOException(e);}
        }
        void close(){if(!live)return;live=false;if(receiver!=null)receiver.close();}
    }"""
    for row in (FIXTURE / "session-stubs.tsv").read_text().splitlines():
        name, body = row.split("\t", 1)
        out[name] = f"package {name.rsplit('.', 1)[0]}; {body}"
    bind = delta.method(text[HANDLES], "        D2Channel.Dispatcher bind(Target authorized")
    published = delta.method(text[HANDLES], "        private final class PublishedSession")
    out["adapter.activity.MemoryTransportProbe"] = (FIXTURE / "MemoryTransport.java.in").read_text().replace(
        "// PRODUCTION_BINDING", bind + published)
    session = text[SESSION]
    session_methods = "".join(delta.method(session, declaration) for declaration in (
        "    D2BinderSession(IBinder root, Runnable unbind, D2SocketTransport.Caller caller,\n"
        "            String targetPackage, String providerAuthority)",
        "    private D2BinderSession(IBinder root, Runnable unbind, D2OperationPermission.Caller caller,",
        "    public void transact(D2Channel connection, D2ServiceRouter.Peer peer, D2Frame request)",
    ))
    out["adapter.activity.D2BinderSession"] = (FIXTURE / "MemorySession.java.in").read_text().replace(
        "// PRODUCTION_SESSION", session_methods)
    out["adapter.activity.SessionProbe"] = (FIXTURE / "SessionProbe.java").read_text()
    out["adapter.packagemanager.Part2Probe"] = (FIXTURE / "Part2Probe.java").read_text()
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--selftest-mutations", action="store_true")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    inputs = set(delta.FILES) | {HANDLES, SESSION, MAPPINGS, PERMISSION, USERS}
    original = {path: (ROOT / path).read_text() for path in sorted(inputs)}
    if mutanchors is not None and mutanchors.only():
        for mutant in MUTANTS:
            mutanchors.check(mutant.name, original[mutant.path], mutant.before)
        mutanchors.done(len(MUTANTS))
    jdk = hostreq.jdk_bin(__file__)
    out = args.out or Path(tempfile.mkdtemp(prefix="p27-part2-"))
    out.mkdir(parents=True, mode=0o700, exist_ok=True)
    (out / "SOURCE-SHA256.json").write_text(json.dumps({
        p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in original}, indent=2) + "\n")
    results = []
    for mutant in [None] + (list(MUTANTS) if args.selftest_mutations else []):
        name = mutant.name if mutant else "baseline"
        work = out / name
        work.mkdir(mode=0o700)
        edited = dict(original)
        if mutant:
            if edited[mutant.path].count(mutant.before) != 1:
                raise ValueError(f"{name}: expected exactly one production mutation anchor")
            edited[mutant.path] = edited[mutant.path].replace(mutant.before, mutant.after)
        for path, content in fixture_sources(edited).items():
            file = work / (path.replace(".", "/") + ".java")
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(content)
        compiled = delta.run(work, "javac", [jdk / "javac", "-d", work / "classes", *sorted(work.rglob("*.java"))])
        status = "NOCOMPILE"
        executions = []
        if not compiled.returncode:
            cases = [mutant.case] if mutant else CASES
            status = "PASS"
            for case in cases:
                run = delta.run(work, case, [jdk / "java", "-cp", work / "classes",
                                            "adapter.packagemanager.Part2Probe", case])
                marker = f"java.lang.AssertionError: {mutant.marker}\n".encode() if mutant else b""
                if mutant:
                    status = "KILLED" if run.returncode and marker in run.stderr else (
                        "SURVIVED" if not run.returncode else "ERROR")
                elif run.returncode:
                    status = "FAIL"
                executions.append({"case": case, "rc": run.returncode})
                if run.returncode:
                    print(run.stderr.decode(errors="replace"), end="")
                    break
        results.append({"id": name, "status": status, "javac_rc": compiled.returncode,
                        "expected_assertion": mutant.marker if mutant else None, "executions": executions})
        (out / "RESULTS.json").write_text(json.dumps(results, indent=2) + "\n")
        print(name, status, flush=True)
        if not mutant and status != "PASS":
            if compiled.returncode:
                print(compiled.stderr.decode(errors="replace"), end="")
            break
    return 0 if results[0]["status"] == "PASS" and all(r["status"] == "KILLED" for r in results[1:]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
