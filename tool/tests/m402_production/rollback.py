#!/usr/bin/env python3
"""Run the public OH install wrapper and HAP staging/rollback methods on host files."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

from host import HERE, command

ROOT = Path("foundation/bundlemanager/bundle_framework/services/bundlemgr/src")
CASES = ("second-rename-fails", "later-failure", "restore-blocked", "success", "ordinary-copy-failure")


def section(text, start, end):
    at = text.index(start)
    return text[at:text.index(end, at)]


def production(repo, oh, head, work):
    for name in ("base_bundle_installer.cpp", "bundle_util.cpp"):
        path = ROOT / name
        source = work / path
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_bytes((oh / path).read_bytes())
        blob = subprocess.check_output(["git", "-C", repo, "show", f"{head}:src/ohos_patches/{path}.patch"])
        command(["patch", "-F0", "--batch", "-p1"], work / f"patch-{name}", cwd=work,
                input=blob).check_returncode()
    installer = (work / ROOT / "base_bundle_installer.cpp").read_text()
    util = (work / ROOT / "bundle_util.cpp").read_text()
    return "\n".join([
        section(installer, "BaseBundleInstaller::~BaseBundleInstaller()", "ErrCode BaseBundleInstaller::InstallBundle("),
        section(installer, "ErrCode BaseBundleInstaller::InstallBundle(\n    const std::vector",
                "ErrCode BaseBundleInstaller::InstallBundleByBundleName("),
        section(installer, "void BaseBundleInstaller::RestoreHaps(", "void BaseBundleInstaller::SendBundleSystemEvent("),
        section(installer, "ErrCode BaseBundleInstaller::CopyHapsToSecurityDir(", "ErrCode BaseBundleInstaller::ParseHapPaths("),
        "#define rename InjectStagingRename",
        section(util, "bool BundleUtil::RenameFile(", "bool BundleUtil::DeleteDir("),
        "#undef rename",
        section(util, "std::string BundleUtil::CopyFileToSecurityDir(", "std::string BundleUtil::GetAppInstallPrefix("),
        section(util, "void BundleUtil::DeleteTempDirs(", "std::vector<uint8_t> BundleUtil::GenerateRandomNumbers("),
    ])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--oh-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--before", required=True)
    parser.add_argument("--candidate", required=True)
    args = parser.parse_args()
    args.out.mkdir(mode=0o700)
    summary = {}
    for mode, rev in (("before", args.before), ("candidate", args.candidate)):
        work = args.out.resolve() / mode
        work.mkdir()
        repo = args.repo.resolve()
        exact = subprocess.check_output(["git", "-C", repo, "rev-parse", f"{rev}^{{commit}}"], text=True).strip()
        if exact != rev:
            parser.error("both inputs require exact full Git commits")
        (work / "production.inc").write_text(production(repo, args.oh_root.resolve(), rev, work))
        binary = work / "rollback"
        command([os.environ.get("CXX", "c++"), "-std=c++17", "-DOH_ADAPTER_ANDROID", "-I", work,
                 HERE / "RollbackHost.cpp", "-o", binary], work / "compile").check_returncode()
        rcs = {}
        for index, case in enumerate(CASES):
            with tempfile.TemporaryDirectory(prefix="case-", dir=work) as path:
                result = command([binary, case], work / f"{index:02}-{case}", cwd=path)
                rcs[case] = result.returncode
                print(f"{mode} {rev} {case} rc={result.returncode}: {result.stdout.decode().strip()}", flush=True)
        summary[mode] = {"head": exact, "rc": rcs}
    (args.out / "comparison.json").write_text(json.dumps(summary, indent=2) + "\n")
    baseline = (1, 1, 1, 0, 0)
    return int(tuple(summary["before"]["rc"].values()) != baseline or any(summary["candidate"]["rc"].values()))


if __name__ == "__main__":
    raise SystemExit(main())
