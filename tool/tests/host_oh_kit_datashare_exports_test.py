#!/usr/bin/env python3
"""R-ADP-121 (T142; iceberg R-ADP-056): liboh_kit_datashare.so must keep data_share's private
OHOS::AppDataFwk::SharedBlock local.  Exported, its mangled names equal relational_store's public
AppDataFwk::SharedBlock in liboh_kit_ability.so (loaded first by the bridge, different layout), and the
kit's own PLT calls bind to that copy: every DataShareResultSet cell read as NULL.

Checks, all offline (pure-Python ELF reading; the Mac nodes have no readelf):
  1. the build: compile_oh_kit_datashare.sh links with -Wl,--version-script=<the map>, and its post-link
     SharedBlock guard block, run as is against stub nm outputs, fails closed (nm fails / lists nothing /
     leaks) and passes a clean list; the map has a 'local: *;' catch-all and no SharedBlock pattern;
  2. the shipped binary out/oh-kit/liboh_kit_datashare.so: no exported SharedBlock member, every exported
     symbol matches a global pattern of the map, and every symbol the bridge imports from the kit
     (out/app-bridge/liboh_adapter_bridge.so undefined symbols matched against the old export set, pinned
     below) is still exported.
--mutants: each edit must make the run fail (the build text, and the old main binary for check 2)."""
import argparse
import fnmatch
import os
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SCRIPT = "build/inner/oh-kit/compile_oh_kit_datashare.sh"
MAP = "build/inner/oh-kit/liboh_kit_datashare.map"
KIT = "out/oh-kit/liboh_kit_datashare.so"
BRIDGE = "out/app-bridge/liboh_adapter_bridge.so"
LEAK = "_ZN4OHOS10AppDataFwk11SharedBlock"
# The bridge's imports from the kit at main 1ad4a6bd (undefined in the bridge, defined by the kit):
# DataShareHelper::Creator (both overloads) and the dataobs DataAbilityObserverStub ctor, dtors and thunks (exact, from nm).
BRIDGE_IMPORTS_FROM_KIT = {
    "_ZN4OHOS5AAFwk23DataAbilityObserverStub15OnRemoteRequestEjRNS_13MessageParcelES3_RNS_13MessageOptionE",
    "_ZN4OHOS5AAFwk23DataAbilityObserverStubC2Ev",
    "_ZN4OHOS5AAFwk23DataAbilityObserverStubD0Ev",
    "_ZN4OHOS5AAFwk23DataAbilityObserverStubD1Ev",
    "_ZN4OHOS5AAFwk23DataAbilityObserverStubD2Ev",
    "_ZN4OHOS9DataShare15DataShareHelper7CreatorERKNS_4sptrINS_13IRemoteObjectEEERKNSt3__112basic_stringIcNS7_11char_traitsIcEENS7_9allocatorIcEEEESF_ib",
    "_ZN4OHOS9DataShare15DataShareHelper7CreatorERKNSt3__112basic_stringIcNS2_11char_traitsIcEENS2_9allocatorIcEEEERKNS0_13CreateOptionsESA_ib",
    "_ZThn120_N4OHOS5AAFwk23DataAbilityObserverStubD0Ev",
    "_ZThn120_N4OHOS5AAFwk23DataAbilityObserverStubD1Ev",
    "_ZTv0_n24_N4OHOS5AAFwk23DataAbilityObserverStubD0Ev",
    "_ZTv0_n24_N4OHOS5AAFwk23DataAbilityObserverStubD1Ev",
    "_ZTv0_n32_N4OHOS5AAFwk23DataAbilityObserverStubD0Ev",
    "_ZTv0_n32_N4OHOS5AAFwk23DataAbilityObserverStubD1Ev",
}


def dynsyms(path):
    """(exported, imported) dynamic symbol names of an ELF64 LE shared object, from .dynsym/.dynstr."""
    data = Path(path).read_bytes()
    if data[:4] != b"\x7fELF" or data[4] != 2 or data[5] != 1:
        raise ValueError(f"{path}: not an ELF64 LE file")
    shoff, = struct.unpack_from("<Q", data, 0x28)
    shentsize, shnum = struct.unpack_from("<HH", data, 0x3A)
    sections = [struct.unpack_from("<IIQQQQIIQQ", data, shoff + i * shentsize) for i in range(shnum)]
    dynsym = [s for s in sections if s[1] == 11]
    if len(dynsym) != 1:
        raise ValueError(f"{path}: {len(dynsym)} .dynsym sections")
    _, _, _, _, off, size, link, _, _, entsize = dynsym[0]
    stroff = sections[link][4]
    exported, imported = set(), set()
    for i in range(1, size // entsize):
        name_off, info, other, shndx, _, _ = struct.unpack_from("<IBBHQQ", data, off + i * entsize)
        name = data[stroff + name_off:data.index(b"\0", stroff + name_off)].decode()
        bind, vis = info >> 4, other & 3
        if not name:
            continue
        if shndx == 0:
            imported.add(name)
        elif bind in (1, 2) and vis in (0, 3):
            exported.add(name)
    return exported, imported


def map_patterns(text):
    body = re.sub(r"#.*", "", text)
    m = re.search(r"global:(.*?)local:(.*?)\}", body, re.S)
    if not m:
        raise ValueError("map has no global:/local: sections")
    glob = [p.strip() for p in m.group(1).split(";") if p.strip()]
    local = [p.strip() for p in m.group(2).split(";") if p.strip()]
    return glob, local


GUARD_CASES = (   # (name, stub nm stdout, stub nm rc, the guard must pass?)
    # nm prints a clean-looking list and then fails: only the nm rc check can stop it
    ("nm-fails", "0000000000001000 T _ZN4OHOS9DataShare18DataShareResultSet9GoToFirstRowEv\n", 3, False),
    ("nm-empty", "", 0, False),
    ("leak", "0000000000001000 T _ZN4OHOS9DataShare18DataShareResultSet9GoToFirstRowEv\n"
             "0000000000002000 T " + LEAK + "C1Ev\n", 0, False),
    ("clean", "0000000000001000 T _ZN4OHOS9DataShare18DataShareResultSet9GoToFirstRowEv\n"
              "0000000000003000 T _ZN4OHOS9DataShare18DataShareResultSet12SetBlockERKNS_10AppDataFwk11SharedBlockE\n", 0, True),
)


def guard_behaviour(script):
    """Run the compile script's own guard block (between its markers) against stub nm outputs."""
    m = re.search(r"^# >>> SharedBlock guard.*?\n(.*?)^# <<< SharedBlock guard", script, re.S | re.M)
    if not m:
        return ["post-link SharedBlock guard block (>>> / <<< markers) missing"]
    problems = []
    with tempfile.TemporaryDirectory(prefix="t142-guard-") as tmp:
        for name, out, rc, should_pass in GUARD_CASES:
            nm = Path(tmp) / f"nm-{name}"
            nm.write_text("#!/bin/sh\ncat <<'NMEOF'\n" + out + "NMEOF\nexit " + str(rc) + "\n" if out else
                          "#!/bin/sh\nexit " + str(rc) + "\n")
            nm.chmod(0o755)
            body = ("set -e\nlog_error() { echo \"ERROR: $*\" >&2; }\n"
                    f"SHIM_NM={nm}\nOUT_SO={tmp}/fake.so\n" + m.group(1) + "\necho GUARD_PASSED\n")
            p = subprocess.run(["bash", "-c", body], capture_output=True, text=True)
            passed = p.returncode == 0 and "GUARD_PASSED" in p.stdout
            if passed != should_pass:
                problems.append(f"guard case {name}: {'passed' if passed else 'failed'} (rc {p.returncode}), "
                                f"want {'pass' if should_pass else 'fail'}")
    return problems


def check(root, kit_so):
    problems = []
    script = (root / SCRIPT).read_text()
    if not re.search(r'DS_MAP="\$SCRIPT_DIR/liboh_kit_datashare\.map"', script):
        problems.append("compile script does not name the map")
    link = re.search(r"shim_link_so [^\n]*\\\n((?:[^\n]*\\\n)*[^\n]*)\n", script)
    if not link or '-Wl,--version-script="$DS_MAP"' not in link.group(0):
        problems.append("shim_link_so is not given -Wl,--version-script=\"$DS_MAP\"")
    problems += guard_behaviour(script)
    glob, local = map_patterns((root / MAP).read_text())
    if local != ["*"]:
        problems.append(f"map local: is {local}, want ['*']")
    if any(fnmatch.fnmatchcase(LEAK + "C1Ev", p) or "SharedBlock" in p for p in glob):
        problems.append("a map global pattern exports SharedBlock")
    exported, _ = dynsyms(kit_so)
    leaked = sorted(s for s in exported if s.startswith(LEAK))
    if leaked:
        problems.append(f"{len(leaked)} SharedBlock member(s) exported, e.g. {leaked[0]}")
    stray = sorted(s for s in exported if not any(fnmatch.fnmatchcase(s, p) for p in glob))
    if stray:
        problems.append(f"{len(stray)} export(s) outside the map's global patterns, e.g. {stray[0]}")
    missing = sorted(BRIDGE_IMPORTS_FROM_KIT - exported)
    if missing:
        problems.append(f"{len(missing)} bridge import(s) no longer exported, e.g. {missing[0]}")
    # The pin must still describe the bridge: each pinned name is an import of the shipped bridge.
    _, bridge_imports = dynsyms(root / BRIDGE)
    stale = sorted(BRIDGE_IMPORTS_FROM_KIT - bridge_imports)
    if stale:
        problems.append(f"{len(stale)} pinned bridge import(s) no longer imported by the bridge (re-pin), e.g. {stale[0]}")
    return problems, len(exported)


def run_mutants():
    mutants = {
        "drop-version-script": (SCRIPT, '    -Wl,--version-script="$DS_MAP" \\\n', ""),
        "guard-grep-never-matches": (SCRIPT, "grep '^_ZN4OHOS10AppDataFwk11SharedBlock') || ds_rc=$?",
                                     "grep '^__never__') || ds_rc=$?"),
        "guard-nm-failure-swallowed": (SCRIPT, '|| { log_error "nm failed on $OUT_SO"; exit 1; }', "|| true"),
        "guard-empty-not-checked": (SCRIPT, '[ -n "$DS_SYMS" ] || { log_error "nm listed no dynamic symbols in $OUT_SO"; exit 1; }', "true"),
        "guard-leak-branch-noop": (SCRIPT, '        echo "$DS_LEAK" >&2\n        exit 1\n', "        :\n"),
        "map-exports-everything": (MAP, "  local:\n    *;\n", "  local:\n    __none__;\n"),
        "map-exports-sharedblock": (MAP, "    *ValueProxy*;\n", "    *ValueProxy*;\n    *SharedBlock*;\n"),
        "old-main-binary": (KIT, None, None),
    }
    ok = True
    for name, (rel, old, new) in mutants.items():
        with tempfile.TemporaryDirectory(prefix=f"t142-{name}-") as tmp:
            root = Path(tmp)
            for f in (SCRIPT, MAP, KIT, BRIDGE):
                (root / f).parent.mkdir(parents=True, exist_ok=True)
                (root / f).write_bytes((REPO / f).read_bytes())
            if old is None and os.environ.get("T142_OLD_KIT"):   # main's pre-map binary, given as a file
                (root / KIT).write_bytes(Path(os.environ["T142_OLD_KIT"]).read_bytes())
            elif old is None:   # the shipped binary replaced by main's pre-map one (git object at the merge-base)
                base = subprocess.run(["git", "-C", str(REPO), "merge-base", "HEAD", "origin/main"],
                                      capture_output=True, text=True).stdout.strip() or "HEAD~1"
                blob = subprocess.run(["git", "-C", str(REPO), "show", f"{base}:{KIT}"], capture_output=True)
                if blob.returncode or not blob.stdout:
                    print(f"MUTANT {name} ERROR: cannot read {base}:{KIT}"); ok = False; continue
                (root / KIT).write_bytes(blob.stdout)
            else:
                text = (root / rel).read_text()
                if text.count(old) != 1:
                    print(f"MUTANT {name} ERROR: anchor not found exactly once in {rel}"); ok = False; continue
                (root / rel).write_text(text.replace(old, new))
            problems, _ = check(root, root / KIT)
            killed = bool(problems)
            print(f"MUTANT {name} {'KILLED' if killed else 'SURVIVED'}: {problems[0] if problems else ''}")
            ok &= killed
    return ok


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mutants", action="store_true")
    args = parser.parse_args()
    problems, n = check(REPO, REPO / KIT)
    for p in problems:
        print(f"FAIL {p}")
    print(f"exports={n} problems={len(problems)}")
    if problems:
        return 1
    print("host_oh_kit_datashare_exports_test: PASS")
    if args.mutants and not run_mutants():
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
