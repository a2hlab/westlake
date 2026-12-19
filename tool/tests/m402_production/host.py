#!/usr/bin/env python3
"""Compile revision-specific OH method bodies and run the same host cases on both trees."""
import argparse
import importlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
HOST_TEST = "host_gms_shared_uid_test"


def command(argv, receipt, **kwargs):
    receipt.parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(list(map(str, argv)), capture_output=True, **kwargs)
    Path(f"{receipt}.stdout").write_bytes(result.stdout)
    Path(f"{receipt}.stderr").write_bytes(result.stderr)
    Path(f"{receipt}.json").write_text(json.dumps({"argv": list(map(str, argv)), "rc": result.returncode}) + "\n")
    return result


def build(tree, oh, work, experiment):
    sys.path.insert(0, str(tree / "tool/tests"))
    for name in (HOST_TEST, "host_apk_set_test", "hostreq", "mutanchors"):
        sys.modules.pop(name, None)
    harness = importlib.import_module(HOST_TEST)
    fixtures = tree / "tool/tests/data/gms_uid"
    jni = tree / "src/framework/app-bridge/package-manager/jni"
    sha = jni / "apk_sha256.cpp"
    generated = work / "harness.cpp"
    binary = work / "harness"
    includes = [oh / "third_party/json/single_include", oh / "third_party/sqlite/include"]
    sources = [generated, sha]
    flags = ["-std=c++17", "-pthread", "-DOH_ADAPTER_ANDROID"]
    fixture = (fixtures / "installer_host.h").read_text()
    if (fixtures / "token_service_host.h").is_file():
        fixture += (fixtures / "token_service_host.h").read_text()
    lifecycle = (fixtures / "lifecycle_cases.cpp").read_text()
    restore_entries = fixtures / "restore_entry_cases.h"
    if restore_entries.is_file():
        lifecycle = lifecycle.replace(
            "int main(int argc, char **argv)",
            restore_entries.read_text() + "\nint main(int argc, char **argv)",
        )
    production = harness.production(tree, oh, work / "oh")
    if not hasattr(harness, "fixture_source") and (
        "RemoveHapTokenInfo(AccessTokenID id, bool isTokenReserved, bool transactional)" in production
    ):
        flags.append("-DHAS_TRANSACTIONAL_TOKEN_DELETE")
    cases = "\n#define main m402LifecycleMain\n" + lifecycle + "\n#undef main\n" + experiment.read_text()
    generated.write_text(harness.fixture_source(fixture, production, cases) if hasattr(harness, "fixture_source")
                         else harness.CPP + fixture + production + cases)
    env = os.environ.copy()
    libraries = ["-l:libsqlite3.so.0", "-lcrypto"]
    if "OH_ADAPTER_APK_READ_VIEWS" in (jni / "apk_manifest_parser.cpp").read_text() or (
        "RealReadView" in lifecycle
    ):
        flags.append("-DOH_ADAPTER_APK_READ_VIEWS")
        zlib = oh / "third_party/zlib/contrib/minizip"
        stubs = work / "stubs"
        (stubs / "hilog").mkdir(parents=True)
        (stubs / "hilog/log.h").touch()
        (stubs / "oh_adapter_log.h").write_text(harness.LOG_STUB)
        includes.extend((jni, stubs, zlib))
        sources.extend((jni / "apk_manifest_parser.cpp", jni / "axml_parser.cpp"))
        signature = jni / "apk_install_signature.cpp"
        if signature.is_file():
            sources.append(signature)
        for name in ("unzip", "ioapi"):
            obj = work / f"{name}.o"
            command([os.environ.get("CC", "cc"), "-c", zlib / f"{name}.c", "-o", obj],
                    work / f"compile-{name}").check_returncode()
            sources.append(obj)
        libraries.append("-lz")
        for key, package in (("APK_VIEW_FIXTURE", "org.example.pinned"),
                             ("APK_VIEW_REPLACEMENT", "org.example.replacement")):
            manifest = work / f"{key}.axml"
            harness.axml(manifest, package, None, harness.APP)
            apk = manifest.with_suffix(".zip")
            with zipfile.ZipFile(apk, "w", compression=zipfile.ZIP_DEFLATED) as output:
                output.write(manifest, "AndroidManifest.xml")
            env[key] = str(apk)
    cc = [os.environ.get("CXX", "c++"), *flags, *[f"-I{path}" for path in includes],
          *sources, *libraries, "-o", binary]
    command(cc, work / "compile").check_returncode()
    return binary, env


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--oh-root", type=Path, required=True)
    parser.add_argument("--before", required=True)
    parser.add_argument("--candidate", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--experiment", type=Path, default=HERE / "HostOrderCases.cpp")
    parser.add_argument("--cases", nargs="+", default=("uid-off", "uid-on", "off-between", "group-identity"))
    parser.add_argument("--expect-before-fail", action="append", default=[],
                        help="named case that must exit 1 on the exact before head")
    args = parser.parse_args()
    if not set(args.expect_before_fail) <= set(args.cases) or len(set(args.cases)) != len(args.cases):
        parser.error("case names must be unique and each expected failure must be selected")
    args.out.mkdir(mode=0o700)
    results = {}
    for side, head in (("before", args.before), ("candidate", args.candidate)):
        resolved = subprocess.check_output(["git", "-C", args.repo, "rev-parse", f"{head}^{{commit}}"], text=True).strip()
        if head != resolved:
            parser.error("--before and --candidate require full exact Git commits")
        work = args.out.resolve() / side
        work.mkdir()
        tree = work / "tree"
        tree.mkdir()
        with tempfile.TemporaryFile() as archive:
            subprocess.run(["git", "-C", args.repo, "archive", resolved, "tool/tests", "src/ohos_patches",
                            "src/framework/app-bridge/package-manager/jni",
                            "src/framework/app-bridge/package-manager/bms"],
                           stdout=archive, check=True)
            archive.seek(0)
            subprocess.run(["tar", "xf", "-", "-C", tree], stdin=archive, check=True)
        binary, env = build(tree, args.oh_root.resolve(), work, args.experiment.resolve())
        outcomes = {}
        for index, case in enumerate(args.cases):
            with tempfile.TemporaryDirectory(prefix="case-", dir=work) as cwd:
                rc = command([binary, case], work / f"{index:02}-{case}", cwd=cwd, env=env).returncode
            outcomes[case] = rc
            print(f"{side} {head} {case} rc={rc}", flush=True)
        results[side] = {"head": head, "rc": outcomes}
    (args.out / "comparison.json").write_text(json.dumps(results, indent=2) + "\n")
    actual = results["before"]["rc"]
    expected = {case: int(case in args.expect_before_fail) for case in args.cases}
    return int(actual != expected or any(results["candidate"]["rc"].values()))


if __name__ == "__main__":
    sys.exit(main())
