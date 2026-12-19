#!/usr/bin/env python3
"""Compare exact production builds inside disposable software guests."""
import argparse
import csv
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

BASE = "514252642310b98125530cd750eaad6632c2f2b4"
PIN = "222f54eaa98ecda623562cf04fae8c0f30dac0dfd37d8996334da001bbd2b01f"
GSF, GMS, VENDING = PACKAGES = (
    "com.google.android.gsf", "com.google.android.gms", "com.android.vending",
)
ISOLATED = "persist.nanhaiplus.bms.isolated_splits"
SHARED = "persist.nanhaiplus.bms.gms_shared_uid"
D2_MASTER = "persist.oh.adapter.gms_d2"
PROFILES = ("all-off", "uid-off", "uid-on", "enable-after")
MASTER_SWITCH_PROFILES = ("all-off", "uid-on")


def digest(path):
    sha = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            sha.update(block)
    return sha.hexdigest()


def frozen_rows(table):
    if digest(table) != PIN:
        raise ValueError("wrong frozen APK manifest")
    with table.open(newline="") as source:
        rows = list(csv.DictReader(source, delimiter="\t"))
    counts = {p: sum(row["package"] == p for row in rows) for p in PACKAGES}
    if len(rows) != 166 or tuple(counts.values()) != (1, 85, 80):
        raise ValueError("wrong frozen APK set")
    return rows


class Guest:
    def __init__(self, launcher, head, profile, out, timeout):
        self.launcher = launcher
        self.head = head
        self.profile = profile
        self.out = out
        self.timeout = timeout
        self.steps = 0
        self.out.mkdir()

    def run(self, label, *argv):
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", label):
            raise ValueError(f"invalid receipt label {label!r}")
        self.steps += 1
        prefix = self.out / f"{self.steps:03}-{label}"
        command = [str(self.launcher), self.head, self.profile, *argv]
        try:
            result = subprocess.run(command, capture_output=True, timeout=self.timeout)
        except subprocess.TimeoutExpired as error:
            Path(f"{prefix}.stdout").write_bytes(error.stdout or b"")
            Path(f"{prefix}.stderr").write_bytes(error.stderr or b"")
            Path(f"{prefix}.json").write_text(json.dumps({"argv": command, "timeout": self.timeout}))
            raise
        Path(f"{prefix}.stdout").write_bytes(result.stdout)
        Path(f"{prefix}.stderr").write_bytes(result.stderr)
        Path(f"{prefix}.json").write_text(json.dumps({"argv": command, "rc": result.returncode}) + "\n")
        return result

    def must(self, label, *argv):
        result = self.run(label, *argv)
        result.check_returncode()
        return result.stdout.decode()

    def install(self, label, *paths, extra=()):
        return self.run(label, "/system/bin/bm", "install", *extra, "-p", *paths)

    def uninstall(self, label, package):
        return self.run(label, "/system/bin/bm", "uninstall", "-n", package)

    def switch(self, key, enabled):
        value = str(enabled).lower()
        self.must(f"set-{key}", "/system/bin/param", "set", key, value)
        actual = self.must(f"get-{key}", "/system/bin/param", "get", key).strip()
        if actual != value:
            raise ValueError(f"parameter readback {key}: {actual!r}")

    def probe(self, label, account, *uids):
        output = self.must(label, "@uid-probe", str(account), *(str(uid) for uid in uids))
        lines = [line[9:] for line in output.splitlines() if line.startswith("M402_UID ")]
        if len(lines) != 1:
            raise ValueError(f"{label}: expected one production Java receipt")
        result = json.loads(lines[0])
        if result["callerUid"] // 200000 != account:
            raise ValueError(f"{label}: unexpected caller account")
        return result


def installed(result):
    output = result.stdout.decode(errors="replace")
    return result.returncode == 0 and "install bundle successfully" in output


def member_names(snapshot, uid):
    return set(snapshot["packagesForUid"].get(str(uid)) or [])


def verify_build(guest, artifacts):
    if not artifacts or any(not path.startswith("/") for path in artifacts):
        raise ValueError("artifact manifest needs absolute guest paths")
    for index, (path, expected) in enumerate(sorted(artifacts.items())):
        actual = guest.must(f"artifact-{index}", "/system/bin/sha256sum", path).split()
        if actual != [expected, path]:
            raise ValueError(f"production artifact differs for {path}")


def order_case(guest, rows, root, account, other, master_switch):
    is_all_off = guest.profile == "all-off"
    on = guest.profile == "uid-on"
    paths = {package: [] for package in PACKAGES}
    for index, row in enumerate(rows):
        path = f"{root}/{row['package']}/{row['member_file']}"
        actual = guest.must(f"apk-{index}", "/system/bin/sha256sum", path).split()
        if actual != [row["sha256"], path]:
            raise ValueError(f"frozen APK differs for {path}")
        paths[row["package"]].append(path)
    if master_switch:
        actual = guest.must("get-d2-master", "/system/bin/param", "get", D2_MASTER)
        if actual != str(on).lower() + " \n":
            raise ValueError("candidate guest must boot with the profile's D2 setting")
    else:
        guest.switch(ISOLATED, not is_all_off)
        guest.switch(SHARED, on)
    before = guest.probe("before", account)
    if master_switch and ("d2Property" not in before or before["d2Property"] != ("true" if on else None)):
        raise ValueError("candidate ART did not receive the profile's D2 setting at boot")
    if before["sharedUid"] >= 0 or any(before["packageUids"][p] >= 0 for p in PACKAGES):
        raise ValueError("profile requires a fresh guest snapshot")
    install_ok = {
        package: installed(guest.install(f"install-{package}", *paths[package]))
        for package in PACKAGES
    }
    after = guest.probe("committed", account)
    uid = after["sharedUid"]
    uids = after["packageUids"]
    checks = {
        "gsf-committed": install_ok[GSF] and uids[GSF] >= 0,
        "gms-commit-matches-split-switch": (
            not install_ok[GMS] and uids[GMS] < 0 if is_all_off else install_ok[GMS] and uids[GMS] >= 0
        ),
        "vending-committed": install_ok[VENDING] and uids[VENDING] >= 0,
        "independent-vending": uids[VENDING] >= 0 and uids[VENDING] not in (uids[GSF], uids[GMS], uid),
    }
    details = {"install_ok": install_ok, "committed": after}
    if on:
        checks["shared-and-reverse"] = uid >= 0 and uid == uids[GSF] == uids[GMS] and (
            member_names(after, uid) == {GSF, GMS}
        )
        if uids[GSF] >= 0 and uids[GMS] >= 0:
            cross = guest.probe("cross-account", other, uids[GSF], uids[GMS])
            checks["cross-account-denied"] = cross["sharedUid"] < 0 and not any(
                member_names(cross, target) & {GSF, GMS} for target in (uids[GSF], uids[GMS])
            )
            deleted = guest.uninstall("remove-gsf", GSF)
            one = guest.probe("one-member", account, uids[GMS])
            checks["one-member"] = deleted.returncode == 0 and "uninstall bundle successfully" in (
                deleted.stdout.decode(errors="replace")
            ) and one["sharedUid"] == uids[GMS] and member_names(one, uids[GMS]) == {GMS}
            deleted = guest.uninstall("remove-gms", GMS)
            last = guest.probe("last-member-removed", account, uids[GMS])
            checks["last-member-removed"] = deleted.returncode == 0 and (
                "uninstall bundle successfully" in deleted.stdout.decode(errors="replace")
                and last["sharedUid"] < 0 and not member_names(last, uids[GMS])
                and last["packageUids"][GSF] < 0 and last["packageUids"][GMS] < 0
            )
    else:
        checks["separate-with-switch-off"] = uid < 0 and uids[GSF] != uids[GMS]
    if guest.profile == "enable-after":
        guest.switch(SHARED, True)
        switched = guest.probe("enabled-after-install", account)
        checks["no-migration-by-property"] = switched["sharedUid"] < 0 and switched["packageUids"] == uids
        details["enabled_after"] = switched
        details["update_ok"] = {
            package: installed(guest.install(f"update-{package}", *paths[package], extra=("-r",)))
            for package in (GSF, GMS)
        }
        updated = guest.probe("after-update-attempt", account)
        details["after_update"] = updated
        checks["plain-update-does-not-enroll"] = not any(details["update_ok"].values()) and (
            updated["sharedUid"] < 0 and updated["packageUids"] == uids
        )
        for package in (GSF, GMS):
            guest.uninstall(f"uninstall-ordinary-{package}", package)
        absent = guest.probe("before-reinstall", account)
        checks["ordinary-removal-proved"] = all(absent["packageUids"][p] < 0 for p in (GSF, GMS))
        details["reinstall_ok"] = {
            package: installed(guest.install(f"fresh-install-{package}", *paths[package]))
            for package in (GSF, GMS)
        }
        reinstalled = guest.probe("after-reinstall", account)
        details["after_reinstall"] = reinstalled
        shared = reinstalled["sharedUid"]
        checks["reinstall-enrolls"] = all(details["reinstall_ok"].values()) and shared >= 0 and (
            shared == reinstalled["packageUids"][GSF] == reinstalled["packageUids"][GMS]
            and member_names(reinstalled, shared) == {GSF, GMS}
        )
    return {"checks": checks, **details}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--launcher", type=Path, required=True, help="local software guest exec adapter")
    parser.add_argument("--candidate", required=True, help="exact candidate Git commit")
    parser.add_argument("--build-manifest", type=Path, required=True, help="exact-head guest artifact hashes")
    parser.add_argument("--out", type=Path, required=True, help="new private receipt directory")
    parser.add_argument("--extension", type=Path, help="Python module with run(guest) returning named bools")
    parser.add_argument("--frozen", type=Path, help="frozen APK TSV required for the built-in cases")
    parser.add_argument("--candidate-legacy-switches", action="store_true",
                        help="use the historical independent switches on an archived candidate")
    parser.add_argument("--apk-root", default="/data/local/tmp/m402-frozen")
    parser.add_argument("--account", type=int, default=100)
    parser.add_argument("--other-account", type=int, default=101)
    parser.add_argument("--timeout", type=int, default=180)
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9a-f]{40}", args.candidate) or args.candidate == BASE:
        parser.error("candidate must be a full Git commit distinct from the baseline")
    if args.account <= 0 or args.other_account <= 0 or args.account == args.other_account:
        parser.error("expected two distinct positive OH accounts")
    if not args.extension and not args.frozen:
        parser.error("built-in cases require --frozen")
    manifest = json.loads(args.build_manifest.read_text())
    for head in (BASE, args.candidate):
        if head not in manifest:
            parser.error(f"production build manifest missing {head}")
    if args.extension:
        spec = importlib.util.spec_from_file_location("m402_extension", args.extension)
        extension = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(extension)
    else:
        rows = frozen_rows(args.frozen)
    args.out.mkdir(mode=0o700)
    good = True
    for side, head in (("baseline", BASE), ("candidate", args.candidate)):
        master_switch = side == "candidate" and not args.candidate_legacy_switches
        profiles = ("extension",) if args.extension else (
            MASTER_SWITCH_PROFILES if master_switch else PROFILES
        )
        for profile in profiles:
            guest = Guest(args.launcher.resolve(), head, profile, args.out / f"{side}-{profile}", args.timeout)
            try:
                verify_build(guest, manifest[head])
                receipt = {"checks": extension.run(guest)} if args.extension else (
                    order_case(guest, rows, args.apk_root, args.account, args.other_account, master_switch)
                )
                if not receipt["checks"] or any(type(value) is not bool for value in receipt["checks"].values()):
                    raise ValueError("expected a nonempty map of named boolean checks")
                receipt["status"] = "PASS" if all(receipt["checks"].values()) else "FAIL"
            except (OSError, subprocess.SubprocessError, ValueError, KeyError) as error:
                receipt = {"status": "UNPROVEN", "error": str(error)}
            good = good and receipt["status"] == "PASS"
            (guest.out / "result.json").write_text(json.dumps({"head": head, "profile": profile, **receipt}, indent=2) + "\n")
            print(f"{side} {profile} {receipt['status']}", flush=True)
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
