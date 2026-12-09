#!/usr/bin/env python3
"""Compile the bona fide host sources, then compile and test each independent mutant."""
import argparse
import csv
import hashlib
import io
import os
from pathlib import Path
import re
import subprocess
import tempfile

TEST_DIR = Path(__file__).resolve().parent
ROOT = TEST_DIR.parents[2]
SOURCE_DIR = ROOT / "src/framework/app-bridge/account/host/java"
BROKER = "AccountBroker.java"
LEDGER = "AccountLedger.java"
PROVIDER = "ManagedAccountProvider.java"
FROZEN_MANIFEST_SHA256 = "222f54eaa98ecda623562cf04fae8c0f30dac0dfd37d8996334da001bbd2b01f"
MUTANTS = (
    ("ignore-grant", BROKER, "if (!ledger.hasGrant(scope)) return new Finish(",
     "if (false) return new Finish(", "pre-consent"),
    ("shared-cache", BROKER, "CachedToken token = tokens.get(scope);",
     "CachedToken token = tokens.entrySet().stream()"
     ".filter(entry -> entry.getKey().account.equals(account))"
     ".findFirst().map(Map.Entry::getValue).orElse(null);", "B grant cannot reuse A cache"),
    ("wrong-authenticator", BROKER, "|| !session.registration.owner.equals(sender)", "",
     "wrong auth peer"),
    ("wrong-return-origin", BROKER, "|| !session.client.equals(origin)", "",
     "B cannot complete"),
    ("wrong-ticket", BROKER, "session.ticket == null || !session.ticket.equals(ticket)",
     "session.ticket == null", "wrong ticket"),
    ("arbitrary-activity", BROKER, "|| !session.registration.activity.equals(component)", "",
     "only registered activity"),
    ("background-launch", BROKER, "|| !directory.mayLaunch(request, session.client)", "",
     "background cannot launch"),
    ("ignore-ui-deadline", BROKER, "|| (session.ticket != null && now >= session.uiDeadline)", "",
     "UI expires at boundary"),
    ("ignore-request-deadline", BROKER, "now >= session.deadline || ", "", "binding timeout sweep"),
    ("no-retry-epoch", BROKER, "session.attempt++;", "", "retry increments epoch"),
    ("ignore-retry-epoch", BROKER, "|| session.attempt != attempt", "", "old service callback"),
    ("unbounded-retry", BROKER, "if (session.attempt >= MAX_ATTEMPTS)",
     "if (false)", "retry cap"),
    ("no-single-use", BROKER, "sessions.remove(request);", "", "timed out result is terminal"),
    ("reuse-expired-token", BROKER, " && now < token.expiresAt", "", "expiry requires"),
    ("no-cache-eviction-on-revoke", BROKER, "tokens.keySet().removeIf(affectedToken);", "",
     "regrant must not reuse"),
    ("return-after-uninstall", BROKER, "!directory.installed(session.client) || ", "",
     "origin removed during UI"),
    ("list-grant-escalation", BROKER, "!account.owner.equals(caller) || ", "",
     "B cannot grant itself"),
    ("audience-overbroadcast", BROKER, "changed.removeIf(peer -> before.contains(peer) && after.contains(peer));", "",
     "no notification on an unchanged grant"),
    ("direct-return-bypass", BROKER, "|| session.returnSender != null", "",
     "sender route cannot use direct"),
    ("sender-redemption-replay", BROKER, "|| session.execution != null", "",
     "redemption is single use"),
    ("sender-mutable-escalation", BROKER, "!session.returnSender.immutable", "true",
     "immutable execution preserves"),
    ("ignore-original-task", BROKER, "|| !session.originalTask.equals(task)", "",
     "wrong task proof"),
    ("ignore-execution-proof", BROKER, "|| !session.execution.equals(execution)", "",
     "wrong execution proof"),
    ("skip-commit-task-recheck", BROKER,
     "if (session.returnSender != null\n"
     "                    && !session.originalTask.equals(directory.originalTask(request, session.client))) {",
     "if (false) {", "task lost after UI return blocks commit"),
    ("no-delegated-account-projection", BROKER, "return visibleAccounts(origin, type);",
     "return List.of();", "provider dispatch lost its verified origin"),
    ("trust-delegated-package-claim", BROKER, " || !origin.packageName.equals(packageName)", "",
     "caller must match target package"),
    ("ignore-frozen-gms-signer", BROKER, "|| !GMS_SIGNER.equals(provider.signingDigest)", "",
     "unfrozen GMS signer"),
    ("ignore-frozen-gms-members", BROKER, " && GMS_APK_SET.equals(approved.apkSetSha256)", "",
     "unfrozen GMS member set"),
    ("ignore-frozen-gms-version", BROKER, "approved.version == GMS_VERSION && ", "",
     "unfrozen GMS version"),
    ("ignore-pinned-gms-generation", BROKER, " && provider.equals(approved.peer)", "",
     "changed installer proof alone denies the active provider query"),
    ("accept-ambiguous-origin", BROKER, "if (packages.size() != 1) return null;",
     "if (packages.isEmpty()) return null;", "active origin with newly ambiguous UID is denied"),
    ("skip-delegate-provider-match", BROKER, "|| !provider.equals(resolveEndpoint(activeProvider))", "",
     "active call cannot be presented by another provider"),
    ("skip-query-installation-recheck", BROKER, "|| !pinnedProvider(provider, type) || !origin.packageName",
     "|| !origin.packageName", "changed installer proof alone denies the active provider query"),
    ("trust-unverified-origin-package-proof", PROVIDER,
     "broker.dispatchDelegatedAccountCall(provider, uidOnlyCaller, accountType",
     "broker.dispatchDelegatedAccountCall(provider, originalCaller, accountType",
     "unverified shared UID origin proof must reject delegation"),
    ("allow-cross-user-delegation", BROKER, "|| provider.user != origin.user", "",
     "cross-user origin must reject delegation"),
    ("reuse-ended-delegation", BROKER, "if (closed || Thread.currentThread() != dispatchThread",
     "if (Thread.currentThread() != dispatchThread", "completed provider call cannot be reused"),
    ("reuse-delegation-on-other-thread", BROKER, " || Thread.currentThread() != dispatchThread", "",
     "another thread cannot reuse an active provider call"),
    ("ignore-reinstalled-origin", BROKER, "|| !origin.equals(resolveEndpoint(inboundCaller))",
     "|| resolveEndpoint(inboundCaller) == null", "fresh UID binding rejects reinstall even with a stale installed answer"),
    ("no-persistence", LEDGER, "Files.move(temporary, file, ATOMIC_MOVE, REPLACE_EXISTING);", "",
     "persist grant"),
    ("ignore-corruption", LEDGER, "if (!MessageDigest.isEqual(digest(payload), expected))",
     "if (false)", "corrupt snapshot rejected"),
    ("pretend-storage-success", BROKER, "return finish(request, Status.STORAGE, null);",
     "return finish(request, Status.OK, null);", "failed commit cannot report consent"),
    ("recover-unconfirmed-snapshot", LEDGER, 'throw new IOException("unconfirmed account ledger write");',
     "snapshot = read(file);", "reopen exposes failed grant"),
    ("close-overlapping-lock-channel", LEDGER,
     'if (!ACTIVE_WRITERS.add(writerKey)) throw new IOException("account ledger already has a writer");',
     "ACTIVE_WRITERS.add(writerKey);", "kernel lock after rejected second writer"),
    ("ui-only-grant", BROKER, "if (!session.uiAccepted || account == null) return Ignore.EVENT;",
     "if (!session.uiAccepted) return Ignore.EVENT;"
     'if (account == null) account = new Account(session.registration.owner, session.type, "synthetic");',
     "UI success alone cannot commit"),
    ("rebind-retains-result-account", BROKER, "session.returnedAccount = null;", "",
     "rebind drops earlier verified account"),
    ("allow-mismatched-login-type", BROKER, "!session.type.equals(type) || ", "",
     "login result with wrong type rejected"),
    ("allow-mismatched-token-account", BROKER, "if (!requested.name.equals(name) || !requested.type.equals(type))",
     "if (false)", "token for a different account rejected"),
)


def frozen_gms_pin(path):
    manifest = path.read_bytes()
    digest = hashlib.sha256(manifest).hexdigest()
    if digest != FROZEN_MANIFEST_SHA256:
        raise ValueError(f"{path}: frozen manifest SHA-256 mismatch ({digest})")
    rows = list(csv.DictReader(io.StringIO(manifest.decode("utf-8")), delimiter="\t"))
    gms = [row for row in rows if row["package"] == "com.google.android.gms"]
    names = {row["member_file"] for row in gms}
    versions = {row["version_code"] for row in gms}
    signers = {row["signer_sha256"] for row in gms}
    if (len(gms) != 85 or len(names) != len(gms)
            or sum(row["split"] == "(base)" for row in gms) != 1
            or len({row["split"] for row in gms}) != len(gms)
            or any(row["op6_arm64_selected"] != "1" for row in gms)
            or any(not re.fullmatch(r"[a-f0-9]{64}", row["sha256"]) for row in gms)
            or len(versions) != 1 or len(signers) != 1):
        raise ValueError(f"{path}: inconsistent GMS member set")
    version, = versions
    signer, = signers
    if not re.fullmatch(r"[1-9][0-9]*", version) or not re.fullmatch(r"[a-f0-9]{64}", signer):
        raise ValueError(f"{path}: invalid GMS version or signer")
    members = "".join(f"{row['member_file']}\t{row['sha256']}\n"
                      for row in sorted(gms, key=lambda row: row["member_file"]))
    apk_set = hashlib.sha256(members.encode("utf-8")).hexdigest()
    print(f"FROZEN {digest} members={len(gms)} version={version} signer={signer} apk_set={apk_set}",
          flush=True)
    return version, signer, apk_set


def compile_and_run(jdk, run_dir, sources, pin):
    run_dir.mkdir()
    paths = []
    for name, source in sources.items():
        path = run_dir / name
        path.write_text(source, encoding="utf-8")
        paths.append(path)
    subprocess.run(
        [jdk / "javac", "--release", "21", "-Xlint:all", "-Werror", "-d", run_dir, *paths],
        check=True, timeout=30,
    )
    return subprocess.run(
        [jdk / "java", "-cp", run_dir, "adapter.account.host.AccountBrokerTest", run_dir / "data", *pin],
        text=True, capture_output=True, timeout=30,
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--frozen-pin", required=True, type=Path)
    parser.add_argument("--mutations", action="store_true")
    args = parser.parse_args()
    pin = frozen_gms_pin(args.frozen_pin)
    jdk = Path(os.environ["JAVA_HOME"]) / "bin"
    provider_source = SOURCE_DIR.parents[1] / "java/ManagedAccountProvider.java"
    files = sorted(SOURCE_DIR.glob("*.java")) + [provider_source, TEST_DIR / "AccountBrokerTest.java"]
    files += sorted((TEST_DIR / "provider").glob("*.java"))
    sources = {path.name: path.read_text(encoding="utf-8") for path in files}
    args.out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.out) as temporary:
        root = Path(temporary)
        baseline = compile_and_run(jdk, root / "baseline", sources, pin)
        print(baseline.stdout, end="", flush=True)
        if baseline.returncode:
            raise RuntimeError(baseline.stderr)
        if not args.mutations:
            return
        for name, filename, original, replacement, assertion in MUTANTS:
            source = sources[filename]
            if source.count(original) != 1:
                raise ValueError(f"{name}: replacement must match once")
            mutant = dict(sources, **{filename: source.replace(original, replacement)})
            result = compile_and_run(jdk, root / name, mutant, pin)
            if result.returncode != 42 or f"ASSERTION: {assertion}" not in result.stderr:
                raise RuntimeError(
                    f"{name}: unexpected exit {result.returncode}\n{result.stdout}{result.stderr}"
                )
            print(f"KILLED {name} | {result.stderr.strip()}", flush=True)
        print(f"PASS {len(MUTANTS)}/{len(MUTANTS)} compiled behavior mutants killed")


if __name__ == "__main__":
    main()
