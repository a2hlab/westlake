#!/usr/bin/env python3
"""Private host setup for P27 PAGE, with the old adapter and a test-only store."""
import argparse
import dataclasses
import hashlib
import json
import os
from pathlib import Path
import select
import shutil
import sqlite3
import subprocess
import sys
import zipfile

FIXTURE = Path(__file__).resolve().parent
TESTS = FIXTURE.parents[1]
TREE = TESTS.parents[1]
sys.path.insert(0, str(TESTS))
import host_apk_set_test as apk_set  # Reuse C-entry stubs and synthetic AXML builder.

PACKAGE = "com.google.android.googlequicksearchbox"
PRIVATE = PACKAGE + ":googleapp"
ALIAS = PACKAGE + ".SearchActivity"
TARGET = "com.google.android.apps.search.googleapp.activity.GoogleAppActivity"
MAIN = "androidx.media3.session.BluetoothValidationActivity"
APK_SHA = "a8d69ccc6ed38619c78d6337241c59b7c026350c897aeed6c5f1f71d410d371e"
ROWS = ((MAIN, PACKAGE), (TARGET, PRIVATE), (ALIAS, PRIVATE))
DEADLINE_SECONDS = 10


@dataclasses.dataclass(frozen=True)
class Installation:
    bundle: str = PACKAGE
    user: int = 100
    uid: int = 20010059
    generation: str = "fixture-install-1"
    apk_sha256: str = APK_SHA


def compile_entry(out, zip_dir=None):
    headers = out / "stub-headers"
    (headers / "hilog").mkdir(parents=True)
    (headers / "hilog/log.h").write_text("#pragma once\n")
    (headers / "oh_adapter_log.h").write_text(apk_set.LOG_STUB)
    stub = out / "entry_stubs.cpp"
    if zip_dir is None:
        (headers / "unzip.h").write_text(apk_set.UNZIP_STUB)
        stub.write_text(apk_set.ENTRY_STUBS)
    else:
        start = apk_set.ENTRY_STUBS.index("bool ApkManifestParser::Parse(")
        end = apk_set.ENTRY_STUBS.index("ApkInstaller::InstallResult", start)
        stub.write_text(apk_set.ENTRY_STUBS[:start] + apk_set.ENTRY_STUBS[end:])
    bms_capture = extract_bms_projection(out)
    jni = TREE / apk_set.JNI
    compiler = os.environ.get("CXX", "c++")
    commands = []
    objects = []
    sources = [
        (FIXTURE / "install_entry.cpp", ["-DP27_HOST_REAL_APK"] if zip_dir else []),
        (FIXTURE / "bms_projection.cpp", ["-I", str(out)]),
        (stub, []),
        (jni / "oh_adapter_install_apk_c_entry.cpp", []),
        (jni / "apk_manifest_parser.cpp", [] if zip_dir else ["-DParse=ParseFromZip"]),
        (jni / "axml_parser.cpp", []),
        (jni / "apk_isolated_facts.cpp", []),
    ]
    if zip_dir:
        sources.extend((jni / name, []) for name in ("apk_page_process.cpp", "apk_sha256.cpp"))
        for name in ("unzip", "ioapi"):
            obj = out / (name + ".o")
            commands.append([os.environ.get("CC", "cc"), "-I", str(zip_dir), "-c",
                             str(zip_dir / (name + ".c")), "-o", str(obj)])
            objects.append(str(obj))
    for source, extra in sources:
        obj = out / (source.stem + ".o")
        command = [compiler, "-std=c++17", "-O0", "-I", str(headers),
                   "-I", str(jni), "-I", str(TREE / apk_set.JSON_INC),
                   *(["-I", str(zip_dir), "-DOH_ADAPTER_APK_READ_VIEWS"] if zip_dir else []),
                   *extra, "-c", str(source), "-o", str(obj)]
        objects.append(str(obj))
        commands.append(command)
    binary = out / "install-entry"
    commands.append([compiler, *objects, *(["-lz", "-lcrypto"] if zip_dir else []), "-o", str(binary)])
    (out / "compile.argv.json").write_text(json.dumps(commands, indent=2) + "\n")
    with (out / "compile.log").open("w") as log:
        for command in commands:
            subprocess.run(command, check=True, stdout=log, stderr=log, timeout=120)
    return binary, bms_capture


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def materialize_inputs(apk, out):
    if sha256_file(apk) != APK_SHA:
        raise ValueError("GSA APK SHA-256 differs from the diagnostic input")
    real = out / "gsa.axml"
    with zipfile.ZipFile(apk) as archive:
        real.write_bytes(archive.read("AndroidManifest.xml"))
    synthetic = out / "gsa-two-pages.axml"
    attrs = [("name", "str", TARGET), ("process", "str", ":googleapp")]
    nodes = [("activity", [("name", "str", MAIN)], []), ("activity", attrs, []),
             ("activity-alias", [("name", "str", ALIAS), ("targetActivity", "str", TARGET)], [])]
    write_axml(synthetic, nodes)
    return real, synthetic


def write_axml(path, nodes, app_attrs=()):
    builder_ids = apk_set.RES.copy()
    try:
        apk_set.RES.update({"process": 0x01010011, "targetActivity": 0x01010202, "enabled": 0x0101000E})
        apk_set.axml(path, PACKAGE, "", [("application", list(app_attrs), nodes)])
    finally:
        apk_set.RES = builder_ids


def bridge_observation(binary, manifest, out, name, mode=None):
    call = [str(binary), *([mode] if mode else []), str(manifest)]
    result = subprocess.run(call, capture_output=True, timeout=DEADLINE_SECONDS)
    (out / (name + ".install.json")).write_bytes(result.stdout)
    (out / (name + ".install.stderr")).write_bytes(result.stderr)
    (out / (name + ".install.rc")).write_text(f"{result.returncode}\n")
    result.check_returncode()
    table = json.loads(result.stdout)
    assert table["bundleName"] == PACKAGE
    selected = {}
    for row in table["abilities"]:
        if row["name"] in dict(ROWS):
            assert row["name"] not in selected
            selected[row["name"]] = row
    return {
        "manifest_sha256": sha256_file(manifest),
        "ability_count": len(table["abilities"]),
        "rows": selected,
    }


def extract_bms_projection(out):
    patch = TREE / apk_set.PATCH
    lines = patch.read_text().splitlines()
    begin, = [i for i, line in enumerate(lines)
              if "std::vector<AdapterAbilityEntry> abilities;" in line and i > 0 and lines[i - 1][1:].strip() == "{"]
    begin -= 1
    end, = [i for i, line in enumerate(lines) if "// Mirror the same list" in line]
    if end <= begin:
        raise ValueError("unexpected BMS PAGE registration source")
    # Compile the production registration block with the real ability ordering helper.
    block = lines[begin:end]
    if any(not line.startswith("+") for line in block):
        raise ValueError("unexpected diff context inside BMS projection")
    added, _ = apk_set.extract(patch.read_text())
    helper_start = added.index("static bool AdapterFeatureSplit(")
    helper_end = added.index("// #131:", helper_start)
    (out / "bms_ordering.inc").write_text(added[helper_start:helper_end])
    (out / "bms_projection.inc").write_text("\n".join(line[1:] for line in block) + "\n")
    process_writes = [i + 1 for i in range(begin, end) if "innerAbility.process" in lines[i]]
    return {"path": apk_set.PATCH, "sha256": sha256_file(patch), "lines": [begin + 1, end + 1],
            "process_write_lines": process_writes}


def project_bms(binary, input_json, out, name, page_active):
    result = subprocess.run([str(binary), "--project-bms", str(input_json), "on" if page_active else "off"],
                            capture_output=True,
                            timeout=DEADLINE_SECONDS)
    (out / (name + ".bms.json")).write_bytes(result.stdout)
    (out / (name + ".bms.stderr")).write_bytes(result.stderr)
    (out / (name + ".bms.rc")).write_text(f"{result.returncode}\n")
    result.check_returncode()
    table = json.loads(result.stdout)
    return {component: table[PACKAGE + ".entry." + component] for component, _ in ROWS}


def persist_fixture(db, install, rows):
    db.touch(exist_ok=False)
    with sqlite3.connect(db) as con:
        con.execute("""CREATE TABLE page (
            bundle TEXT NOT NULL, user_id INTEGER NOT NULL, app_uid INTEGER NOT NULL,
            generation TEXT NOT NULL, apk_sha256 TEXT NOT NULL,
            component TEXT NOT NULL, process TEXT NOT NULL,
            PRIMARY KEY (bundle, user_id, component)
        )""")
        con.executemany("INSERT INTO page VALUES (?, ?, ?, ?, ?, ?, ?)",
                        [(*dataclasses.astuple(install), *row) for row in rows])
    con.close()


def load_fixture(db, bundle, user, component):
    with sqlite3.connect(db.as_uri() + "?mode=ro", uri=True) as con:
        row = con.execute("""SELECT bundle,user_id,app_uid,generation,apk_sha256,process FROM page
                             WHERE bundle=? AND user_id=? AND component=?""",
                          (bundle, user, component)).fetchone()
    con.close()
    return row


def worker(db, request):
    print("READY", flush=True)
    if sys.stdin.readline() != "sample\n":
        return 42
    row = load_fixture(db, request["bundle"], request["user"], request["component"])
    if row != (*request["installation"], request["process"]):
        print(json.dumps({"verdict": "DENIED", "component": request["component"]}))
        return 41
    print(json.dumps({"verdict": "BOUND", "pid": os.getpid(), "host_uid": os.getuid(),
                      "installation": list(row[:-1]), "process": row[-1],
                      "component": request["component"]}))
    return 0


def request(install, component, process, **overrides):
    params = {"bundle": install.bundle, "user": install.user, "installation": dataclasses.astuple(install),
              "component": component, "process": process}
    return params | overrides


def launch_worker(db, message):
    command = [sys.executable, "-I", str(FIXTURE / "replay.py"), "--worker",
               str(db), json.dumps(message)]
    return subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True)


def read_ready(process):
    ready, _, _ = select.select([process.stdout], [], [], DEADLINE_SECONDS)
    if not ready or process.stdout.readline() != "READY\n":
        raise RuntimeError("worker did not report readiness")


def finish(process):
    out, err = process.communicate("sample\n", timeout=DEADLINE_SECONDS)
    if err.strip():
        raise RuntimeError(err)
    return process.returncode, json.loads(out)


def exercise_workers(db, install, pair, expected, out):
    workers = []
    result = []
    try:
        for message in pair:
            workers.append(launch_worker(db, message))
        for process in workers:
            read_ready(process)
        assert all(process.poll() is None for process in workers)
        assert len(pair) == len(workers) == len(expected)
        for message, process, rc in zip(pair, workers, expected):
            actual, proof = finish(process)
            assert actual == rc and proof["component"] == message["component"]
            if rc == 0:
                assert proof["pid"] == process.pid and proof["host_uid"] == os.getuid()
                assert proof["installation"] == list(dataclasses.astuple(install))
                assert proof["process"] == message["process"]
            else:
                assert proof["verdict"] == "DENIED"
            result.append(proof | {"rc": actual})
        out.write_text(json.dumps(result, indent=2) + "\n")
        return result
    finally:
        for process in workers:
            if process.poll() is None:
                process.kill()
            process.communicate(timeout=DEADLINE_SECONDS)


def replay(apk, out, zip_dir):
    out.mkdir(mode=0o700)
    binary, bms_capture = compile_entry(out, zip_dir)
    real, synthetic = materialize_inputs(apk, out)
    if zip_dir:
        with zipfile.ZipFile(out / "synthetic.apk", "x") as wrapper:
            wrapper.write(synthetic, "AndroidManifest.xml")
        synthetic = out / "synthetic.apk"
    source = apk if zip_dir else real
    if zip_dir:
        deployed = out / "installed"
        deployed.mkdir()
        source = deployed / "base.apk"
        shutil.copyfile(apk, source)
        source.chmod(0o600)
        marker = deployed / ".nh_page_lease"
        marker.touch(mode=0o444)
    observed = {
        "apk_sha256": APK_SHA, "bms_source": bms_capture,
        "real_on": bridge_observation(binary, source, out, "gsa-on",
                                      "--page-apk" if zip_dir else "--page-fixture"),
        "synthetic_on": bridge_observation(binary, synthetic, out, "synthetic-on", "--page-fixture"),
        "real_off": bridge_observation(binary, source, out, "gsa-off"),
    }
    try:
        for name in ("real_on", "synthetic_on"):
            assert {name: row["process"] for name, row in observed[name]["rows"].items()} == dict(ROWS)
        assert set(observed["real_off"]["rows"]) == set(dict(ROWS))
        assert all("process" not in row for row in observed["real_off"]["rows"].values())
        actual = json.loads((out / "gsa-on.install.json").read_text())
        assert not zip_dir or actual["pageGeneration"]
        counts = {}
        for row in actual["abilities"]:
            process = row["process"]
            counts[process] = counts.get(process, 0) + 1
        assert counts == {"": 128, PACKAGE: 1, PACKAGE + ":googleapp": 134}, counts

    except (AssertionError, KeyError):
        print("FAIL MP1 PAGE installer identity", flush=True)
        raise
    bms_rows = project_bms(binary, out / "gsa-on.install.json", out, "gsa-on", True)
    assert {name: row["process"] for name, row in bms_rows.items()} == dict(ROWS)
    if zip_dir:
        admitted = actual["pageGeneration"]
        assert admitted and all(row["generation"] == admitted for row in bms_rows.values())
    else:
        assert not actual.get("pageGeneration")
        assert all(row.get("generation", "") == "" for row in bms_rows.values())
    bms_off = project_bms(binary, out / "gsa-on.install.json", out, "gsa-dirty-off", False)
    assert all(row == {"bundle": PACKAGE, "process": ""} for row in bms_off.values())
    observed["bms_rows"] = bms_rows
    observed["bms_dirty_off"] = bms_off
    (out / "SOURCE-OBSERVATIONS.json").write_text(json.dumps(observed, indent=2) + "\n")
    print("PASS MP1 PAGE installer identity", flush=True)

    # Invalid Activity declarations and a disabled alias on the same APK fixture.
    bad = ["com.evil.shared", PACKAGE + ":", PACKAGE + ":../x", ":has space", ":" + "a" * 260, ":search", ":interactor",
           ":playcore_dialog_wrapper_activity", ":playcore_missing_splits_activity"]
    aliases = [("activity", [("name", "str", f"{PACKAGE}.Bad{i}"), ("process", "str", raw)], [])
               for i, raw in enumerate(bad)]
    alias_filters = [("intent-filter", [], [
        ("action", [("name", "str", "android.intent.action.MAIN")], []),
        ("category", [("name", "str", "android.intent.category.LAUNCHER")], []),
    ])]
    aliases.extend([("activity", [("name", "str", TARGET), ("process", "str", ":googleapp")], []),
                    ("activity-alias", [("name", "str", ALIAS), ("targetActivity", "str", TARGET),
                                        ("enabled", "bool", False)], alias_filters)])
    bad_axml = out / "negative.axml"
    write_axml(bad_axml, aliases)
    if zip_dir:
        with zipfile.ZipFile(out / "negative.apk", "x") as wrapper:
            wrapper.write(bad_axml, "AndroidManifest.xml")
        bad_axml = out / "negative.apk"
    bridge_observation(binary, bad_axml, out, "negative", "--page-fixture")
    active = json.loads((out / "negative.install.json").read_text())["abilities"]
    assert all(row["process"] == "" for row in active if row["name"].startswith(PACKAGE + ".Bad"))
    assert next(row for row in active if row["name"] == ALIAS)["isMainAbility"] is False
    if zip_dir:
        impostor = out / "wrong-bytes.apk"
        shutil.copyfile(apk, impostor)
        impostor.chmod(0o600)
        with impostor.open("r+b") as stream:
            stream.seek(0)
            stream.write(b"X")
        rejection = subprocess.run([str(binary), "--page-apk", str(impostor)], capture_output=True,
                                   text=True, timeout=DEADLINE_SECONDS)
        (out / "wrong-bytes.stderr").write_text(rejection.stderr)
        assert rejection.returncode == 3 and "entry returned -8" in rejection.stderr
        missing = subprocess.run([str(binary), "--page-apk", str(out / "missing.apk")],
                                 capture_output=True, text=True, timeout=DEADLINE_SECONDS)
        (out / "missing-apk.stderr").write_text(missing.stderr)
        assert missing.returncode == 3 and "entry returned -9" in missing.stderr
        held_marker = marker.with_name("held-marker")
        marker.rename(held_marker)
        missing_marker = subprocess.run([str(binary), "--page-apk", str(source)],
                                        capture_output=True, text=True, timeout=DEADLINE_SECONDS)
        (out / "missing-marker.stderr").write_text(missing_marker.stderr)
        assert missing_marker.returncode == 3 and "entry returned -9" in missing_marker.stderr
        held_marker.rename(marker)
        for name, path, expected_rc in (
            ("admitted", source, 0), ("digest-mismatch", impostor, -8),
            ("read-failure", out / "missing.apk", -9),
        ):
            result = subprocess.run([str(binary), "--probe-page-apk", str(path)],
                                    text=True, capture_output=True, timeout=DEADLINE_SECONDS)
            (out / f"preflight-{name}.stdout").write_text(result.stdout)
            (out / f"preflight-{name}.stderr").write_text(result.stderr)
            assert result.returncode == (0 if expected_rc == 0 else 3)
            assert int(result.stdout) == expected_rc
        # The Gallery broker can provide a readable fd even when foundation
        # cannot resolve the requested name. Exercise that production binding.
        denied_name = out / "gallery-not-visible.apk"
        for name, path, expected_rc in (("bound-admitted", source, 0), ("bound-mismatch", impostor, -8)):
            with path.open("rb") as supplied:
                supplied.seek(17)
                fd = supplied.fileno()
                result = subprocess.run(
                    [str(binary), "--probe-page-apk-bound", str(denied_name), str(fd)],
                    pass_fds=(fd,), text=True, capture_output=True, timeout=DEADLINE_SECONDS)
                assert supplied.tell() == 17
            (out / f"preflight-{name}.stdout").write_text(result.stdout)
            (out / f"preflight-{name}.stderr").write_text(result.stderr)
            assert result.returncode == (0 if expected_rc == 0 else 3)
            assert int(result.stdout) == expected_rc
        print("PASS MP2 PAGE install admission", flush=True)
    else:
        print("SKIP MP2 PAGE install admission: requires --zip-dir", flush=True)

    install = Installation()
    golden = out / "page-fixture.sqlite3"
    persist_fixture(golden, install, [(component, row["process"]) for component, row in bms_rows.items()])
    default = request(install, MAIN, PACKAGE)
    alias = request(install, ALIAS, PRIVATE)
    positive = exercise_workers(golden, install, [default, alias], [0, 0], out / "two-live-workers.json")
    assert positive[0]["pid"] != positive[1]["pid"]
    assert positive[0]["process"] != positive[1]["process"]
    assert load_fixture(golden, PACKAGE, install.user, TARGET)[-1] == PRIVATE
    observed_db = out / "closed-fixture.sqlite3"
    persist_fixture(observed_db, install, [(component, row["process"] or row["bundle"])
                                          for component, row in bms_off.items()])
    exercise_workers(observed_db, install, [default, alias], [0, 41], out / "closed-collapse.json")
    negatives = [
        request(install, ALIAS, PACKAGE),
        request(install, "fixture.MissingActivity", PRIVATE),
        request(install, ALIAS, PRIVATE, user=101),
        request(install, ALIAS, PRIVATE, bundle="fixture.unrelated"),
        request(dataclasses.replace(install, uid=install.uid + 1), ALIAS, PRIVATE),
        request(dataclasses.replace(install, generation="fixture-stale"), ALIAS, PRIVATE),
    ]
    exercise_workers(golden, install, negatives, [41] * len(negatives), out / "identity-negatives.json")
    print("PASS MP6 INSTALL: OFF omits process and ignores the same ON fixture JSON")
    print("PASS PAGE STORE: distinct concurrent worker PIDs, one installation, two process names; 6/6 negatives")
    print("SCOPE: production C entry + parser, extracted BMS PAGE projection, private SQLite + host workers")


def main():
    if len(sys.argv) == 4 and sys.argv[1] == "--worker":
        return worker(Path(sys.argv[2]), json.loads(sys.argv[3]))
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--apk", type=Path, required=True)
    args.add_argument("--out", type=Path, required=True)
    args.add_argument("--zip-dir", type=Path, help="Linux only: use real minizip/APK and the pinned C ABI")
    args.add_argument("--tree", type=Path, default=TREE)
    opts = args.parse_args()
    globals()["TREE"] = opts.tree.resolve()
    replay(opts.apk.resolve(), opts.out.resolve(), opts.zip_dir and opts.zip_dir.resolve())
    return 0


if __name__ == "__main__":
    sys.exit(main())
