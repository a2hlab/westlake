#!/usr/bin/env python3
"""Replay the actual native installer entry against staged APK files."""
import argparse
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq
try:
    import mutanchors
except ImportError:
    mutanchors = None

from host_apk_set_test import LOG_STUB, axml

ROOT = Path(__file__).resolve().parents[2]
JNI = ROOT / "src/framework/app-bridge/package-manager/jni"
JSON = ROOT / "src/framework/oh-kit/mmi/pristine/third_party/json/single_include"
FIXTURES = Path(__file__).with_name("fixtures")
RULE = JNI / "apk_xuser_grant.cpp"
PINS = JNI / "apk_xuser_pins.inc"
GMS = "com.google.android.gms"
GSF = "com.google.android.gsf"
VENDING = "com.android.vending"
PACKAGES = {GMS: "264032035", GSF: "34", VENDING: "85354840"}
CROSS_USERS = "android.permission.INTERACT_ACROSS_USERS"
UNLISTED = "org.example.unlisted"
OH_GRANT = "ohos.permission.INTERACT_ACROSS_LOCAL_ACCOUNTS"
LIVE_ROOT = "/data/service/el1/public/bms/bundle_manager_service/stream_install"
# The hook lets the controller replace a pathname after its fd was read.
HOOK = "    if (!SamePath(root.get(), session.c_str(), dirIdentity)"


@dataclass(frozen=True)
class Mutation:
    label: str
    anchor: str
    change: str
    case: str
    warn_reason: Optional[str] = None


MUTANTS = (
    Mutation("XUSER-BASE-BYTES", " || !MatchDigest(current, *expected)", "", "changed-base"),
    Mutation("XUSER-SET-SIZE", 'return seen.size() == set.size - 1 ? nullptr : "missing-pinned-split";',
             "return nullptr;", "missing-split"),
    Mutation("XUSER-ORDINARY-PACKAGE",
             'return {false, declaredCrossUsers ? "package-not-pinned" : nullptr};',
             'return {split.empty(), nullptr};', "unlisted"),
    Mutation("XUSER-STAGING-SWAP", "!SamePath(root.get(), session.c_str(), dirIdentity)\n"
             "        || std::any_of(paths.begin(), paths.end(), [&](const auto& member) {\n"
             "            return !SamePath(dir.get(), member.first.c_str(), member.second);\n"
             "        })", "false", "staging-swap"),
    Mutation("XUSER-BAD-SPLIT", 'if (pin == set.end()) return "split-digest-not-pinned";',
             "if (pin == set.end()) pin = set.pins + 1;", "base-hit-split-miss"),
    Mutation("XUSER-HARD-LINK", " || result.identity.st_nlink != 1", "", "hard-link"),
    Mutation("XUSER-EXTRA-SPLIT", 'if (seen.size() >= set.size - 1) return "unexpected-split-count";',
             "if (seen.size() >= set.size - 1) continue;", "extra-split"),
    # The final fstatat still rejects a followed symlink. The observed reason
    # distinguishes the open-time rejection from that independent guard.
    Mutation("XUSER-SYMLINK", "openat(dir, name, O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK)",
             "openat(dir, name, O_RDONLY | O_CLOEXEC | O_NONBLOCK)", "symlink", "stream-staging-changed"),
    Mutation("XUSER-DIGEST-EIO", 'return {false, base ? "UNKNOWN-base-byte-evidence" : "UNKNOWN-split-byte-evidence"};',
             "return {base, nullptr};", "digest-read-eio"),
    Mutation("XUSER-WRITABLE", " && (st.st_mode & (S_IWGRP | S_IWOTH)) == 0", "", "writable"),
    Mutation("XUSER-UNDECLARED", 'if (base && !declaredCrossUsers) return {false, "permission-not-declared"};',
             "", "undeclared"),
)
PARSER_TAGS_MUTATION = (
    "XUSER-PARSER-ORDINARY-ONLY",
    '(elemName == "uses-permission" || elemName == "uses-permission-sdk-23" ||\n'
    '                        elemName == "uses-permission-sdk-m")',
    'elemName == "uses-permission"',
)
PARSER_POSITION_MUTATION = (
    "XUSER-PARSER-ANY-POSITION",
    'stateStack.size() == 2 && state == State::IN_MANIFEST &&\n'
    '                       (elemName == "uses-permission" || elemName == "uses-permission-sdk-23" ||\n'
    '                        elemName == "uses-permission-sdk-m")',
    'elemName == "uses-permission" || elemName == "uses-permission-sdk-23" ||\n'
    '                       elemName == "uses-permission-sdk-m"',
)


def require(condition, detail):
    if not condition:
        raise AssertionError(detail)


def run(out, name, argv, env=None):
    (out / f"{name}.argv.json").write_text(json.dumps(list(map(str, argv))) + "\n")
    with (out / f"{name}.stdout").open("w") as stdout, (out / f"{name}.stderr").open("w") as stderr:
        result = subprocess.run(argv, stdout=stdout, stderr=stderr, env=env, timeout=180)
    (out / f"{name}.rc").write_text(f"{result.returncode}\n")
    if result.returncode:
        sys.stderr.write((out / f"{name}.stderr").read_text())
        raise RuntimeError(f"{name} failed with rc {result.returncode}")
    return (out / f"{name}.stdout").read_text(), (out / f"{name}.stderr").read_text()


def make_apk(path, package, split=None, variant=b"baseline", declaration=CROSS_USERS,
             declaration_tag="uses-permission", application_permissions=()):
    from zipfile import ZIP_STORED, ZipFile, ZipInfo

    manifest = path.with_suffix(".axml")
    children = [] if not declaration else [(declaration_tag, [("name", "str", declaration)], [])]
    if application_permissions:
        nested = [(tag, [("name", "str", name)], []) for tag, name in application_permissions]
        children.append(("application", [], nested))
    axml(manifest, package, split, children)
    with ZipFile(path, "w") as apk:
        for name, contents in (("AndroidManifest.xml", manifest.read_bytes()), ("fixture.bin", variant)):
            apk.writestr(ZipInfo(name), contents, compress_type=ZIP_STORED)
    path.chmod(0o600)
    manifest.unlink()


def change_byte(path):
    with path.open("r+b") as apk:
        offset = path.stat().st_size - 2
        apk.seek(offset)
        value = apk.read(1)[0]
        apk.seek(offset)
        apk.write(bytes([value ^ 1]))


def copy_staged(source, destination):
    path = Path(shutil.copyfile(source, destination))
    path.chmod(0o600)
    return path


def fixture_pins(staged):
    from hashlib import sha256

    lines = []
    for index, (package, files) in enumerate(staged.items()):
        lines.append(f"constexpr Pin kMember{index}[] = {{")
        for path, split in files:
            digest = sha256(path.read_bytes()).hexdigest()
            lines.append(f'    {{"{split}", "{digest}", {path.stat().st_size}}},')
        lines.append("};")
    lines.append("constexpr ApkSet kSets[] = {")
    for index, package in enumerate(staged):
        lines.append(f'    {{"{package}", kMember{index}, std::size(kMember{index})}},')
    lines.append("};")
    return "\n".join(lines) + "\n"


def grant_output(out, name, binary, paths, count, reason=None, env=None):
    stdout, stderr = run(out, name, [binary, *paths], env)
    manifests = [json.loads(line) for line in stdout.splitlines()]
    require(paths and len(manifests) == len(paths), f"{name}: missing manifest output")
    expected = {"name": OH_GRANT, "systemGrant": True, "acl": True}
    grants = []
    for path, manifest in zip(paths, manifests):
        require(manifest["srcApkPath"] == str(path), name)
        permissions = manifest.get("ohPermissions", [])
        entries = [entry for entry in permissions if entry["name"] == OH_GRANT]
        require(not entries or (not manifest["splitName"] and entries == [expected]), name)
        grants.extend(entries)
        if not manifest["splitName"]:
            acl_count = sum(entry["acl"] for entry in permissions)
            counts = re.findall(r"^\[I\] ohPermissions=(\d+) \(.*?, acl=(\d+),", stderr, re.M)
            # The entry can log twice when the caller retries with a larger buffer.
            require(counts and all((int(total), int(acl)) == (len(permissions), acl_count)
                                   for total, acl in counts), (name, counts, len(permissions), acl_count))
    require(len(grants) == count, (name, len(grants), count, stderr))
    if reason:
        require(re.search(r"^\[W\] XUSER_ACL_WITHHELD .* reason=" + re.escape(reason) + "$", stderr, re.M),
                f"{name}: missing XUSER_ACL_WITHHELD reason={reason}\n{stderr}")
    return stderr


def prepare_cases(stage):
    originals = {}
    for number, (package, splits) in enumerate(((GMS, ("config.hi",)), (GSF, ()), (VENDING, ("phonesky",))), 10):
        session = stage / str(number)
        session.mkdir(mode=0o700)
        files = [(session / "base.apk", "")]
        make_apk(files[0][0], package)
        for split in splits:
            file = session / f"split_{split}.apk"
            make_apk(file, package, split, declaration=None)
            files.append((file, split))
        originals[package] = files

    cases = {}

    def copy(package, name):
        session = stage / str(20 + len(cases))
        session.mkdir(mode=0o700)
        paths = [copy_staged(file, session / file.name) for file, _ in originals[package]]
        cases[name] = paths
        return paths

    for package in originals:
        copy(package, package)
    change_byte(copy(GSF, "changed-base")[0])
    missing = copy(GMS, "missing-split")
    missing.pop().unlink()
    extra = copy(GMS, "extra-split")
    extra.append(copy_staged(extra[1], extra[1].with_name("another.apk")))
    split = copy(GMS, "base-hit-split-miss")[1]
    # A same-length payload change keeps the parsed package/split valid and
    # reaches the split digest comparison rather than the file-size gate.
    make_apk(split, GMS, "config.hi", variant=b"changed!", declaration=None)
    require(split.stat().st_size == originals[GMS][1][0].stat().st_size, "bad-split fixture size")
    for case, declaration, tag in (("unlisted", CROSS_USERS, "uses-permission"),
                                    ("unlisted-full", CROSS_USERS + "_FULL", "uses-permission"),
                                    ("unlisted-sdk23", CROSS_USERS, "uses-permission-sdk-23"),
                                    ("unlisted-sdkm", CROSS_USERS + "_FULL", "uses-permission-sdk-m"),
                                    ("unlisted-ordinary", "android.permission.INTERNET", "uses-permission")):
        make_apk(copy(GSF, case)[0], UNLISTED, declaration=declaration, declaration_tag=tag)
    copy(GSF, "staging-swap")
    link = copy(GSF, "symlink")[0]
    link.unlink()
    link.symlink_to(originals[GSF][0][0])
    hard_link = copy(GSF, "hard-link")[0]
    os.link(hard_link, hard_link.with_suffix(".link"))
    copy(GSF, "digest-read-eio")
    writable = copy(GSF, "writable")[0]
    writable.chmod(0o666)
    no_declaration = copy(GSF, "undeclared")[0]
    make_apk(no_declaration, GSF, declaration=None)
    make_apk(copy(GSF, "pinned-sdk23")[0], GSF, declaration_tag="uses-permission-sdk-23")
    make_apk(copy(GSF, "unlisted-nested")[0], UNLISTED, declaration=None, application_permissions=(
        ("uses-permission", CROSS_USERS),
        ("uses-permission-sdk-23", CROSS_USERS),
        ("uses-permission-sdk-m", CROSS_USERS + "_FULL"),
    ))
    return originals, cases


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selftest-mutations", action="store_true")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--frozen-root", type=Path)
    args = parser.parse_args()
    source = RULE.read_text()
    if args.selftest_mutations and mutanchors is not None and mutanchors.only():
        for mutation in MUTANTS:
            mutanchors.check(mutation.label, source, mutation.anchor)
        parser_source = (JNI / "apk_manifest_parser.cpp").read_text()
        for label, before, _ in (PARSER_TAGS_MUTATION, PARSER_POSITION_MUTATION):
            mutanchors.check(label, parser_source, before)
        mutanchors.done(len(MUTANTS) + 2)
    test = Path(__file__).name
    if sys.platform != "linux":
        hostreq.skip(test, "Linux OpenSSL and the OH minizip sources are required")
    oh = Path(os.environ.get("OH_ROOT", str(Path.home() / "oh")))
    minizip = oh / "third_party/zlib/contrib/minizip"
    if not all((minizip / file).is_file() for file in ("unzip.c", "ioapi.c")) or not shutil.which("pkg-config"):
        hostreq.skip(test, "OpenSSL development flags and the OH minizip sources are required")
    flags = subprocess.run(["pkg-config", "--cflags", "--libs", "openssl"], capture_output=True, text=True)
    if flags.returncode:
        hostreq.skip(test, "OpenSSL development flags are required")
    from shlex import split as shell_words

    frozen_members = {}
    if args.frozen_root:
        for package, version in PACKAGES.items():
            members = args.frozen_root / package / version / "members"
            source_paths = sorted(members.glob(f"{package}__{version}__*.apk"),
                                  key=lambda path: (not path.name.endswith("__base.apk"), path.name))
            require(len(source_paths) == {GMS: 85, GSF: 1, VENDING: 80}[package],
                    f"{package}: unexpected frozen member count ({len(source_paths)})")
            frozen_members[package] = source_paths

    out = args.out.resolve() if args.out else Path(tempfile.mkdtemp(prefix="xuser-install-receipt-"))
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="xuser-stream-") as tmp:
        staging = Path(tmp)
        stubs = out / "stubs"
        (stubs / "hilog").mkdir(parents=True)
        (stubs / "hilog/log.h").write_text("#pragma once\n")
        (stubs / "oh_adapter_log.h").write_text(LOG_STUB)
        originals, cases = prepare_cases(staging)
        (out / "fixture_pins.inc").write_text(fixture_pins(originals))
        # Pin the no-declaration APK itself so dropping the declaration gate
        # reaches the normal positive endpoint with the same fixture bytes.
        undeclared_pins = {**originals, GSF: [(cases["undeclared"][0], "")]}
        (out / "undeclared_pins.inc").write_text(fixture_pins(undeclared_pins))
        sdk23_pins = {**originals, GSF: [(cases["pinned-sdk23"][0], "")]}
        (out / "sdk23_pins.inc").write_text(fixture_pins(sdk23_pins))
        actual = source.replace(LIVE_ROOT, str(staging))
        require(source.count(LIVE_ROOT) == source.count(HOOK) == 1, "staging hook anchors")
        # Host-only deterministic injection, before the production fstatat check.
        injected = actual.replace(HOOK, """    if (const char* replacement = getenv("NH_XUSER_REPLACE")) {
        if (rename(replacement, path.c_str()) != 0) std::abort();
    }
""" + HOOK, 1)
        read_call = "const ssize_t bytes = read(fd.get(), buffer.data(), buffer.size());"
        require(injected.count(read_call) == 1, "read injection anchor")
        injected = injected.replace(read_call, """const ssize_t bytes = getenv("NH_XUSER_READ_EIO")
            ? (errno = EIO, -1) : read(fd.get(), buffer.data(), buffer.size());""", 1)
        injected = '#include <cstdlib>\n#include <cstdio>\n' + injected
        inc = ["-I", str(stubs), "-I", str(JNI), "-I", str(JSON), "-I", str(minizip), "-I", str(out)]
        cc, cxx = os.environ.get("CC", "cc"), os.environ.get("CXX", "c++")
        objects = []
        for file in ("unzip.c", "ioapi.c"):
            target = out / (file + ".o")
            run(out, f"compile-{file}", [cc, "-O2", "-c", minizip / file, "-o", target])
            objects.append(target)
        for file in ("oh_adapter_install_apk_c_entry.cpp", "apk_manifest_parser.cpp", "axml_parser.cpp",
                     "permission_mapper.cpp", "p27_gms_xuser_entry.cpp", "p27_gms_xuser_entry_stubs.cpp"):
            target = out / (file + ".o")
            directory = FIXTURES if file.startswith("p27_") else JNI
            run(out, f"compile-{file}", [cxx, "-std=c++17", "-O2", *inc, "-c", directory / file, "-o", target])
            objects.append(target)

        def build(label, text, link_objects=None):
            objects_dir = out / "linked"
            objects_dir.mkdir(exist_ok=True)
            rule = objects_dir / f"{label}.cpp"
            binary = objects_dir / label
            rule.write_text(text)
            run(out, f"build-{label}", [cxx, "-std=c++17", "-O2", *inc, rule,
                                         *(objects if link_objects is None else link_objects),
                                         *shell_words(flags.stdout), "-lz", "-o", binary])
            return binary

        def replacement():
            path = cases["staging-swap"][0]
            copy_staged(originals[GSF][0][0], path)
            new = path.with_suffix(".replacement")
            make_apk(new, GSF, variant=b"changed!")
            new.chmod(0o600)
            return {**os.environ, "NH_XUSER_REPLACE": str(new)}

        fixture = injected.replace('"apk_xuser_pins.inc"', '"fixture_pins.inc"')
        binary = build("baseline", fixture)
        undeclared_fixture = injected.replace('"apk_xuser_pins.inc"', '"undeclared_pins.inc"')
        undeclared_binary = build("baseline-undeclared", undeclared_fixture)
        for package in originals:
            paths = cases[package]
            stderr = grant_output(out, f"positive-{package}", binary, paths, 1)
            require("XUSER_ACL_WITHHELD" not in stderr, stderr)
        expected = {
            "changed-base": "base-digest-not-pinned",
            "missing-split": "missing-pinned-split",
            "extra-split": "unexpected-split-count",
            "base-hit-split-miss": "split-digest-not-pinned",
            "staging-swap": "stream-staging-changed",
            "symlink": "UNKNOWN-base-byte-evidence",
            "hard-link": "UNKNOWN-base-byte-evidence",
            "digest-read-eio": "UNKNOWN-base-byte-evidence",
            "writable": "UNKNOWN-base-byte-evidence",
            "undeclared": "permission-not-declared",
            "unlisted": "package-not-pinned",
            "unlisted-full": "package-not-pinned",
            "unlisted-sdk23": "package-not-pinned",
            "unlisted-sdkm": "package-not-pinned",
        }

        def case_env(case):
            if case == "staging-swap":
                return replacement()
            if case == "digest-read-eio":
                return {**os.environ, "NH_XUSER_READ_EIO": "1"}
            return None

        for case, reason in expected.items():
            program = undeclared_binary if case == "undeclared" else binary
            stderr = grant_output(out, case, program, cases[case], 0, reason, case_env(case))
            if case == "base-hit-split-miss":
                require(re.search(r"XUSER_ACL_WITHHELD bundle=com.google.android.gms split=config.hi", stderr), stderr)
            if case in ("unlisted", "unlisted-full", "unlisted-sdk23", "unlisted-sdkm"):
                require(f"[W] XUSER_ACL_WITHHELD bundle={UNLISTED} split= reason={reason}" in stderr, stderr)
        stderr = grant_output(out, "unlisted-ordinary", binary, cases["unlisted-ordinary"], 0)
        require("XUSER_ACL_WITHHELD" not in stderr, stderr)
        sdk23_fixture = injected.replace('"apk_xuser_pins.inc"', '"sdk23_pins.inc"')
        sdk23_binary = build("baseline-sdk23", sdk23_fixture)
        stderr = grant_output(out, "pinned-sdk23", sdk23_binary, cases["pinned-sdk23"], 1)
        require("XUSER_ACL_WITHHELD" not in stderr, stderr)
        print("PASS native entry: 3 original positive bundles, 11 original mutation-paired negatives, 2 WARN controls",
              flush=True)
        print("PASS SDK declarations: 2 unlisted WARN/zero ACL, 1 pinned SDK-23 ACL", flush=True)
        stderr = grant_output(out, "unlisted-nested", binary, cases["unlisted-nested"], 0)
        require(re.search(r"^\[I\] ohPermissions=0 \(declared=0,", stderr, re.M), stderr)
        require("XUSER_ACL_WITHHELD" not in stderr, stderr)
        print("PASS nested declarations: all 3 tags under application ignored, zero ACL, no WARN", flush=True)

        if frozen_members:
            official = build("official", actual)
            for index, (package, source_paths) in enumerate(frozen_members.items(), 40):
                session = staging / str(index)
                session.mkdir(mode=0o700)
                paths = [copy_staged(path, session / path.name) for path in source_paths]
                stderr = grant_output(out, f"frozen-{package}", official, paths, 1)
                require("XUSER_ACL_WITHHELD" not in stderr, stderr)
                print(f"PASS frozen {package}: {len(paths)} APK(s), one exact ACL", flush=True)

        if args.selftest_mutations:
            require(len({m.case for m in MUTANTS}) == len(MUTANTS), "duplicate mutation cases")
            parser_negatives = ("unlisted-sdk23", "unlisted-sdkm")
            require({m.case for m in MUTANTS} == set(expected) - {"unlisted-full", *parser_negatives},
                    "missing paired control")
            for mutation in MUTANTS:
                case = mutation.case
                source = undeclared_fixture if case == "undeclared" else fixture
                require(source.count(mutation.anchor) == 1, mutation.label)
                mutant = build(mutation.label, source.replace(mutation.anchor, mutation.change, 1))
                count = 0 if mutation.warn_reason else 1
                stderr = grant_output(out, mutation.label + "-mutant", mutant, cases[case], count,
                                      mutation.warn_reason, case_env(case))
                if mutation.warn_reason:
                    require(f"reason={expected[case]}\n" not in stderr, (mutation.label, stderr))
                observation = "changed WARN to " + mutation.warn_reason if mutation.warn_reason else "unexpectedly emitted ACL"
                print(f"{mutation.label} KILLED {case}: {observation}", flush=True)
            def build_parser_mutant_objects(mutation):
                label, before, after = mutation
                parser_source = (JNI / "apk_manifest_parser.cpp").read_text()
                require(parser_source.count(before) == 1, label)
                parser_mutant_path = out / f"{label}-parser.cpp"
                parser_mutant_path.write_text(parser_source.replace(before, after, 1))
                parser_mutant_obj = out / f"{label}-parser.o"
                run(out, f"compile-{label}", [cxx, "-std=c++17", "-O2", *inc,
                                              "-c", parser_mutant_path, "-o", parser_mutant_obj])
                return [parser_mutant_obj if obj.name == "apk_manifest_parser.cpp.o" else obj for obj in objects]

            label = PARSER_TAGS_MUTATION[0]
            mutant_objects = build_parser_mutant_objects(PARSER_TAGS_MUTATION)
            parser_binary = build(label, fixture, mutant_objects)
            for case in parser_negatives:
                stderr = grant_output(out, f"{label}-{case}", parser_binary, cases[case], 0)
                require("XUSER_ACL_WITHHELD" not in stderr, (case, stderr))
            parser_sdk23_binary = build(f"{label}-pinned", sdk23_fixture, mutant_objects)
            stderr = grant_output(out, f"{label}-pinned-sdk23", parser_sdk23_binary,
                                  cases["pinned-sdk23"], 0, "permission-not-declared")
            print(f"{label} KILLED sdk-declarations: both WARNs and pinned ACL missing", flush=True)
            label = PARSER_POSITION_MUTATION[0]
            parser_binary = build(label, fixture, build_parser_mutant_objects(PARSER_POSITION_MUTATION))
            stderr = grant_output(out, f"{label}-unlisted-nested", parser_binary, cases["unlisted-nested"], 0,
                                  "package-not-pinned")
            require(re.search(r"^\[I\] ohPermissions=0 \(declared=3,", stderr, re.M), stderr)
            print(f"{label} KILLED unlisted-nested: collected 3 declarations and emitted WARN", flush=True)
            print(f"M403-XUSER install mutants {len(MUTANTS) + 2}/{len(MUTANTS) + 2}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
