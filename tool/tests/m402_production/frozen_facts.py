#!/usr/bin/env python3
"""Read every pinned APK using the shipped manifest parsers and OH minizip."""
import argparse
import csv
import json
import os
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile

from run import PACKAGES, digest, frozen_rows


def inspect_graph(package, members):
    base = members[""]
    splits = {name: item for name, item in members.items() if name}
    if not base["isolatedSplits"]:
        return "ordinary"
    kinds = lambda key: {kind.strip() for item in members.values()
                         for kind in item.get(key, "").split(",") if kind.strip()}
    if base["isSplitRequired"] and not kinds("requiredSplitTypes") <= kinds("splitTypes"):
        raise ValueError(f"{package}: missing split types")
    for name, item in splits.items():
        if item.get("usesSplitNoName"):
            raise ValueError(f"{package}: {name}: uses-split has no name")
        key = "usesSplit" if item["isFeatureSplit"] else "configForSplit"
        seen = {name}
        while key in item:
            dep = item[key]
            if dep in seen or dep not in splits or not splits[dep]["isFeatureSplit"]:
                raise ValueError(f"{package}: {name}: broken feature edge {dep!r}")
            seen.add(dep)
            item = splits[dep]
            key = "usesSplit"
    return "isolated-with-splits" if splits else "isolated-base-only"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tree", type=Path, required=True)
    parser.add_argument("--oh-root", type=Path, required=True)
    parser.add_argument("--frozen", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    sys.path.insert(0, str(args.tree.resolve() / "tool/tests"))
    from host_apk_set_test import extract, PATCH

    _, checkset = extract((args.tree / PATCH).read_text())
    if not checkset:
        raise ValueError("production AdapterCheckApkSet not found")
    rows = frozen_rows(args.frozen)
    jni = args.tree / "src/framework/app-bridge/package-manager/jni"
    zlib = args.oh_root / "third_party/zlib/contrib/minizip"
    json_include = args.oh_root / "third_party/json/single_include"
    with tempfile.TemporaryDirectory(prefix="m402-frozen-") as directory:
        work = Path(directory)
        paths = []
        for row in rows:
            original = Path(row["absolute_path"])
            if original.name != row["member_file"]:
                raise ValueError(f"wrong frozen APK name: {original}")
            path = work / row["member_file"]
            shutil.copyfile(original, path)
            if path.stat().st_size != int(row["bytes"]) or digest(path) != row["sha256"]:
                raise ValueError(f"wrong frozen APK bytes: {original}")
            paths.append(path)
        (work / "checkset.inc").write_text(checkset)
        (work / "hilog").mkdir()
        (work / "hilog/log.h").touch()
        (work / "oh_adapter_log.h").write_text(
            "#define LOGD(...)\n#define LOGI(...)\n#define LOGW(...)\n#define LOGE(...)\n"
        )
        objects = []
        for name in ("unzip", "ioapi"):
            obj = work / f"{name}.o"
            subprocess.run([os.environ.get("CC", "cc"), "-c", str(zlib / f"{name}.c"), "-o", str(obj)], check=True)
            objects.append(str(obj))
        binary = work / "frozen-facts"
        subprocess.run([
            os.environ.get("CXX", "c++"), "-std=c++17", "-I", str(work), "-I", str(jni),
            "-I", str(zlib), "-I", str(json_include), str(Path(__file__).with_name("FrozenFacts.cpp")),
            *[str(jni / name) for name in ("apk_isolated_facts.cpp", "apk_manifest_parser.cpp", "axml_parser.cpp")],
            *objects, "-lz", "-o", str(binary),
        ], check=True)
        output = subprocess.check_output([str(binary), *map(str, paths)], text=True)
    records = [json.loads(line) for line in output.splitlines()]
    decisions = {row["gate_package"]: row["decisions"] for row in records if "gate_package" in row}
    facts = [row for row in records if "gate_package" not in row]
    if len(facts) != len(rows):
        raise ValueError("incomplete APK facts")
    grouped = {package: {} for package in PACKAGES}
    headers = ("package", "version_code", "member_file", "bytes", "sha256", "split",
               "ordinaryIsolatedSplits", "isolatedSplits", "isFeatureSplit", "isSplitRequired",
               "usesSplit", "usesSplitNoName", "configForSplit", "requiredSplitTypes", "splitTypes")
    args.out.mkdir(mode=0o700)
    with (args.out / "FROZEN-FACTS.tsv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, headers, delimiter="\t", extrasaction="ignore")
        writer.writeheader()
        for row, item in zip(rows, facts):
            name = "" if row["split"] == "(base)" else row["split"]
            group = grouped[row["package"]]
            if item["package"] != row["package"] or item["ordinarySplitName"] != name or (
                item.get("split", "") != name or item["versionCode"] != int(row["version_code"])
                or item["versionCodeMajor"] != 0 or name in group
            ):
                raise ValueError(f"manifest identity mismatch: {row['member_file']}")
            group[name] = item
            writer.writerow({**row, **item, "split": row["split"],
                             "configForSplit": item.get("configForSplit", "<absent>")})
    summary = {}
    for package, members in grouped.items():
        summary[package] = {"members": len(members), "base": members[""],
                            "graph": inspect_graph(package, members), "split_gate": decisions[package]}
        want = {"off": package != PACKAGES[1], "on": True,
                "on_mismatched_installer": package == PACKAGES[0]}
        if decisions[package] != want:
            raise ValueError(f"unexpected split gate decisions for {package}: {decisions[package]}")
    (args.out / "FROZEN-SUMMARY.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
