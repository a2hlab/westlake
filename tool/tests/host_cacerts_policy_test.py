#!/usr/bin/env python3
# host-suite: covers tool/tests/host_cacerts_policy_test.py out/oh-service/**
# host-suite: covers src/ohos_patches/base/security/selinux_adapter/** build/inner/oh-service/**
"""Host test (Linux, checkpolicy) of T178 (R-ADP-124): the shipped policy lets an app read certificates through the
new labels, and no domain loses certificate reads by them.

out/oh-service/policy.31 is decompiled to CIL (checkpolicy -b -M -C); attributes are expanded through their
typeattributeset lines, and a permission is granted when an allow rule names the domain (or an attribute holding it),
the type (or an attribute holding it) and the class with that permission.  Checked:
  - normal_hap: etc_file lnk_file read (the link /system/etc/security/cacerts);
  - normal_hap: system_etc_file dir {search open read getattr}, file {open read getattr} (the Android set);
  - no loss: every domain that reads a certificate as before T178 (system_file dir search + file open/read: the dir
    under /system(/.*)?) still reads it as system_etc_file.  A domain that could reach /system/etc/security/cacerts
    before had nothing there to read, so the link label takes nothing away.
  - control: the expansion is not vacuous -- some domain lacks system_etc_file file read (the check can fail).
  - the shipped file_contexts resolves every referenced type in the shipped binary policy.
  - the rebuilt policy preserves the pinned DAYU600 factory policy and adds
    only PAGE lease access and the pinned S3 delta to the previous adapter policy.
checkpolicy: $CHECKPOLICY, else checkpolicy on PATH; off Linux or with none, skipped (rc 77); a CHECKPOLICY that is
set but not executable FAILS.
Run: CHECKPOLICY=/path/to/checkpolicy python3 tool/tests/host_cacerts_policy_test.py
Use --selftest-mutations with SECILC (or secilc on PATH) to recompile binary
negative controls for the PAGE lease type and a factory permission.
"""
import hashlib
from itertools import product
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq   # noqa: E402
try:
    import mutanchors
except ImportError:
    mutanchors = None

T = "host_cacerts_policy_test.py"
ROOT = Path(__file__).resolve().parents[2]
POLICY_ARTIFACTS = ROOT / "out/oh-service"
LEASE_TYPE = "nh_page_apk_lease"
LEASE_MUTANT = "MISSING-PAGE-LEASE-POLICY-TYPE"
FACTORY_MUTANT = "MISSING-FACTORY-PROCESSDUMP-SEARCH"
FACTORY_POLICY = "5246cdb84c3a44916da5cf9b6d9841d1025097e1:out/oh-service/policy.31"
FACTORY_SHA256 = "da472de06670ad27201ad446c9a6872b1db55f2d865ee6ae6c7e3c63bd7e704c"
PREVIOUS_POLICY = "9f20893e4b6725582f9065852614225b039944bc:out/oh-service/policy.31"
FACTORY_RULE = "(allow hiview processdump (dir (search)))"
LEASE_TRANSITION = '(typetransition installs data_app_el1_file file ".nh_page_lease" nh_page_apk_lease)'
S3_TYPES = {"oh_android_mount", "oh_android_mount_exec", "nh_android_mountpoint", "nh_android_selector"}
# The D600 debug policy expands the new S3 types through the platform's
# attributes. Pin the complete sorted AV and transition additions for those
# types so new grants between existing types cannot pass as an S3 change.
S3_DELTA_SHA256 = "135a1ef14a6c00a85958f1f5eeb78959ab696fe5afed1fdf6583fe2d4779c569"

ATTRSET = re.compile(r"^\(typeattributeset (\S+) \((.*)\)\)\s*$", re.M)
ALLOW = re.compile(r"^\(allow (\S+) (\S+) \((\S+) \(([^)]*)\)\)\)\s*$", re.M)


def load(cil):
    members = defaultdict(set)            # attribute -> types
    for a, body in ATTRSET.findall(cil):
        if "(" in body:                   # and / or / not expressions: not used by the rules checked here
            continue
        members[a].update(body.split())
    of = defaultdict(set)                 # type -> {itself, every attribute holding it}
    for a, ts in members.items():
        for t in ts:
            of[t].add(a)
    allow = defaultdict(set)              # (src, tgt, class) -> perms, on the names as written
    for s, t, c, perms in ALLOW.findall(cil):
        allow[(s, t, c)].update(perms.split())
    return members, of, allow


def perms(of, allow, src, tgt, cls):
    got = set()
    for s in of[src] | {src}:
        for t in of[tgt] | {tgt}:
            got |= allow.get((s, t, cls), set())
    return got


def decompile(checkpolicy, policy, output):
    result = subprocess.run([checkpolicy, "-b", "-M", "-C", "-o", str(output), str(policy)],
                            capture_output=True, text=True, timeout=60)
    if result.returncode or not output.is_file() or not output.stat().st_size:
        raise RuntimeError(f"checkpolicy could not read {policy} (rc {result.returncode}): {result.stderr.strip()}")
    return output.read_text()


def policy_types(cil):
    types = set()
    for line in cil.splitlines():
        if line.startswith(("(type ", "(typealias ")):
            if not line.endswith(")"):
                raise RuntimeError(f"invalid type declaration: {line}")
            _, name = line[1:-1].split()
            types.add(name)
    if not types:
        raise RuntimeError("binary policy has no decoded type declarations")
    return types


def missing_context_types(contexts, cil):
    referenced = set()
    for line in contexts.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        _, context = line.rsplit(maxsplit=1)
        if context != "<<none>>":
            fields = context.split(":", 3)
            if len(fields) < 3 or not all(fields[:3]):
                raise RuntimeError(f"invalid file context: {line}")
            referenced.add(fields[2])
    if not referenced:
        raise RuntimeError("file_contexts has no type references")
    return referenced - policy_types(cil)


def compile_mutant(cp, cil, work, name):
    secilc = os.environ.get("SECILC") or shutil.which("secilc")
    if not secilc:
        raise RuntimeError("set SECILC for the binary mutation")
    mutated_cil = work / f"{name}.cil"
    mutated_cil.write_text(cil)
    mutant = work / f"{name}.policy.31"
    subprocess.run([secilc, "-M", "true", "-c", "31", "-o", str(mutant),
                    "-f", str(work / f"{name}.file_contexts"), str(mutated_cil)], check=True, timeout=120)
    return decompile(cp, mutant, work / f"{name}.decoded.cil")


def reject_missing_lease(cp, contexts, cil, work):
    replacement = "nh_page_apk_lease_mutation"
    defined = policy_types(cil)
    if LEASE_TYPE not in defined or replacement in defined:
        raise RuntimeError("PAGE lease type mutation input is invalid")
    mutated = re.sub(r"(?<=[(\s])" + LEASE_TYPE + r"(?=[)\s])", replacement, cil)
    decoded = compile_mutant(cp, mutated, work, "missing-lease")
    return missing_context_types(contexts, decoded) == {LEASE_TYPE}


def historical_policy(revision, output):
    data = subprocess.check_output(["git", "-C", str(ROOT), "cat-file", "blob", revision], timeout=30)
    output.write_bytes(data)
    return hashlib.sha256(data).hexdigest()


def factory_losses(factory, baseline_cil, candidate_cil, work):
    work.mkdir()
    result = subprocess.run(
        ["bash", str(ROOT / "build/inner/oh-service/selinux_lost_rules.sh"),
         str(baseline_cil), str(candidate_cil), str(work), str(factory)],
        env=dict(os.environ, BUILD_INNER_INVOKED="1"), capture_output=True, text=True, timeout=120,
    )
    if result.returncode not in (0, 1):
        raise RuntimeError(f"factory comparison failed (rc {result.returncode}): {result.stderr.strip()}")
    return (work / "lost_factory.txt").read_text().splitlines()


def expanded_access(cil):
    """Split decompiled AV rules into per-type, per-permission entries."""
    concrete = policy_types(cil)
    attrs = defaultdict(set)
    for line in cil.splitlines():
        if line.startswith("(typeattributeset "):
            match = ATTRSET.fullmatch(line)
            if not match:
                raise RuntimeError(f"unsupported typeattributeset: {line}")
            name, body = match.groups()
            attrs[name].update(body.split())
    for name, members in attrs.items():
        if members - concrete:
            raise RuntimeError(f"non-concrete members in {name}")
    rules = set()
    normal = ("(allow ", "(auditallow ", "(dontaudit ", "(neverallow ")
    extended = ("(allowx ", "(auditallowx ", "(dontauditx ", "(neverallowx ")
    for line in cil.splitlines():
        if line.lstrip().startswith("(booleanif "):
            raise RuntimeError("conditional policy cannot use this comparison")
        if not line.startswith(normal + extended):
            continue
        kind, src, dst, body = line[1:-1].split(maxsplit=3)
        if line.startswith(normal):
            klass, *permissions = body.replace("(", " ").replace(")", " ").split()
        else:
            # Preserve the entire extended permission expression, including ranges.
            klass, permissions = "extended", [body]
        sources = attrs.get(src, {src})
        pairs = ((name, name) for name in sources) if dst == "self" else product(sources, attrs.get(dst, {dst}))
        for source, target in pairs:
            if source not in concrete or target not in concrete:
                raise RuntimeError(f"unresolved access type: {line}")
            rules.update((kind, source, target, klass, permission) for permission in permissions)
    if not rules:
        raise RuntimeError("binary policy has no decoded access rules")
    return rules


def check_policy_delta(cp, cil, work):
    policy = work / "factory.policy.31"
    factory_path = work / "factory.cil"
    if historical_policy(FACTORY_POLICY, policy) != FACTORY_SHA256:
        raise RuntimeError("unexpected DAYU600 factory policy digest")
    decompile(cp, policy, factory_path)
    losses = factory_losses(policy, factory_path, work / "policy.cil", work / "factory-diff")
    print(f"DAYU600 {FACTORY_SHA256[:8]}: {len(losses)} lost")
    for rule in losses:
        print(f"FAIL factory rule lost: {rule}")

    previous_policy = work / "previous.policy.31"
    historical_policy(PREVIOUS_POLICY, previous_policy)
    previous = decompile(cp, previous_policy, work / "previous.cil")
    old = expanded_access(previous)
    new = expanded_access(cil)
    removed = old - new
    added = new - old
    s3_access = {rule for rule in added if S3_TYPES.intersection(rule[1:3])}
    lease_access = {rule for rule in added if LEASE_TYPE in rule[1:3]} - s3_access
    unrelated = added - s3_access - lease_access
    before_types = policy_types(previous)
    after_types = policy_types(cil)
    previous_transitions = {line for line in previous.splitlines() if line.startswith("(typetransition ")}
    transitions = {line for line in cil.splitlines() if line.startswith("(typetransition ")}
    added_transitions = transitions - previous_transitions
    s3_transitions = added_transitions - {LEASE_TRANSITION}
    s3_lines = [" ".join(rule) for rule in s3_access] + list(s3_transitions)
    s3_digest = hashlib.sha256("".join(line + "\n" for line in sorted(s3_lines)).encode("ascii")).hexdigest()
    print(f"S3 expanded access: {len(s3_access)} additions, {len(s3_transitions)} transitions, sha256 {s3_digest}")
    delta_ok = (
        bool(lease_access) and not removed and not unrelated
        and after_types - before_types == S3_TYPES | {LEASE_TYPE} and before_types <= after_types
        and LEASE_TRANSITION in added_transitions and previous_transitions <= transitions
        and s3_digest == S3_DELTA_SHA256
    )
    print(f"expanded adapter access: {len(removed)} removed, {len(unrelated)} unrelated additions, "
          f"{len(lease_access)} lease additions")
    for rule in sorted(removed | unrelated):
        print("FAIL unexpected access delta:", *rule)
    if not delta_ok:
        print("FAIL policy delta differs from the PAGE lease and S3 contracts")
    return not losses and delta_ok, policy, factory_path


def reject_missing_factory_rule(cp, cil, policy, baseline, work):
    if cil.splitlines().count(FACTORY_RULE) != 1:
        raise RuntimeError("factory rule mutation target is absent or ambiguous")
    control = compile_mutant(cp, cil, work, "factory-roundtrip")
    control_losses = factory_losses(policy, baseline, work / "factory-roundtrip.decoded.cil",
                                   work / "roundtrip-factory-diff")
    mutant_cil = "\n".join(line for line in cil.splitlines() if line != FACTORY_RULE) + "\n"
    mutant = compile_mutant(cp, mutant_cil, work, "missing-factory")
    losses = factory_losses(policy, baseline, work / "missing-factory.decoded.cil", work / "mutant-factory-diff")
    # secilc prunes unused attributes during CIL round trips. Require the
    # mutation to add exactly this loss over the round-trip positive control.
    new_losses = set(losses) - set(control_losses)
    before, after = expanded_access(control), expanded_access(mutant)
    print(f"factory round-trip comparison: {len(new_losses)} additional losses: {sorted(new_losses)}")
    return (
        set(losses) == set(control_losses) | {FACTORY_RULE} and new_losses == {FACTORY_RULE}
        and before - after == {("allow", "hiview", "processdump", "dir", "search")} and after <= before
    )


def main():
    mutations = "--selftest-mutations" in sys.argv
    if mutations:
        if mutanchors is None:
            raise RuntimeError("missing mutation anchor helper")
        source = Path(__file__).read_text()
        anchors = (
            (LEASE_MUTANT, "mutated = " + "re.sub("),
            (FACTORY_MUTANT, "if line " + "!= FACTORY_RULE"),
        )
        valid = [mutanchors.check(name, source, anchor) for name, anchor in anchors]
        if mutanchors.only():
            mutanchors.done(len(anchors))
        if not all(valid):
            raise RuntimeError("invalid binary policy mutation anchor")
    hostreq.require_linux(T, "checkpolicy decompiles the binary policy; the OH host build is Linux")
    cp = os.environ.get("CHECKPOLICY")
    if cp is not None and not (os.path.isfile(cp) and os.access(cp, os.X_OK)):
        raise RuntimeError(f"CHECKPOLICY={cp} is not an executable file")
    if cp is None:
        cp = shutil.which("checkpolicy")
        if not cp:
            hostreq.skip(T, "no checkpolicy (set CHECKPOLICY)")

    failed = 0
    with tempfile.TemporaryDirectory() as d:
        work = Path(d)
        cil = decompile(cp, POLICY_ARTIFACTS / "policy.31", work / "policy.cil")
        contexts = (POLICY_ARTIFACTS / "file_contexts").read_text()
        missing = missing_context_types(contexts, cil)
        print("file_contexts type check:", f"missing {', '.join(sorted(missing))}" if missing else "PASS")
        failed += bool(missing)
        policy_ok, factory, factory_cil = check_policy_delta(cp, cil, work)
        failed += not policy_ok
        if mutations and not missing:
            killed = reject_missing_lease(cp, contexts, cil, work)
            print(f"{LEASE_MUTANT} {'KILLED' if killed else 'SURVIVED'} ({LEASE_TYPE})")
            failed += not killed
        if mutations and policy_ok:
            killed = reject_missing_factory_rule(cp, cil, factory, factory_cil, work)
            print(f"{FACTORY_MUTANT} {'KILLED' if killed else 'SURVIVED'} ({FACTORY_RULE})")
            failed += not killed
    members, of, allow = load(cil)
    domains = sorted(members.get("domain", set()))
    print("decompiled: %d lines, %d attributes, %d allow rules, %d domains" % (cil.count("\n"), len(members),
                                                                               len(allow), len(domains)))

    def need(ok, name):
        nonlocal failed
        print(("ok   " if ok else "FAIL ") + name)
        failed += 0 if ok else 1

    need(len(domains) > 100 and "normal_hap" in domains, "the domain attribute expands (normal_hap among %d)" % len(domains))
    need("read" in perms(of, allow, "normal_hap", "etc_file", "lnk_file"), "normal_hap: etc_file lnk_file read")
    need({"search", "open", "read", "getattr"} <= perms(of, allow, "normal_hap", "system_etc_file", "dir"),
         "normal_hap: system_etc_file dir search open read getattr")
    need({"open", "read", "getattr"} <= perms(of, allow, "normal_hap", "system_etc_file", "file"),
         "normal_hap: system_etc_file file open read getattr")
    before = [x for x in domains if "search" in perms(of, allow, x, "system_file", "dir")
              and {"open", "read"} <= perms(of, allow, x, "system_file", "file")]
    lost = [x for x in before if not ("search" in perms(of, allow, x, "system_etc_file", "dir")
                                      and {"open", "read"} <= perms(of, allow, x, "system_etc_file", "file"))]
    need(len(before) > 0 and not lost, "no loss: %d domains read certificates as system_file, all still read them as "
         "system_etc_file%s" % (len(before), (" (lost: %s)" % " ".join(lost)) if lost else ""))
    lacking = [x for x in domains if "read" not in perms(of, allow, x, "system_etc_file", "file")]
    need(len(lacking) > 0, "control: %d domains lack system_etc_file file read (the check can fail)" % len(lacking))
    print("%s: %s" % (T, "FAIL" if failed else "PASS"))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
