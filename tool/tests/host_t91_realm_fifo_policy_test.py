#!/usr/bin/env python3
"""Host test of T91's Realm FIFO rule: normal_hap may create / use / remove named FIFOs in its appdat data directory.

Part A (any host): tool/tests/cil_closure.py on a small CIL -- nested attributes on both sides, dontaudit and other
classes kept apart, a type outside the closure ignored; and the source: zz_adapter_appdata/system/normal_hap.te holds
exactly the one allow, and apply_ohos_patches.sh's P3 list copies it.
Part B (Linux with checkpolicy, $CHECKPOLICY or PATH): the shipped out/oh-service/policy.31 decompiled (-b -M -C) and
queried over the attribute closure (C760's query): the fifo_file allows of normal_hap -> appdat grant exactly
{create getattr open read unlink write}, and no dontaudit covers that pair.  Without checkpolicy, or off Linux, part B
prints a SKIP line (parts not run, tool/tests/run_host_suite.py).
Run: [CHECKPOLICY=/path/to/checkpolicy] python3 tool/tests/host_t91_realm_fifo_policy_test.py
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cil_closure   # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
TE = ROOT / "src/ohos_patches/base/security/selinux_adapter/sepolicy/ohos_policy/zz_adapter_appdata/system/normal_hap.te"
AOP = ROOT / "build/inner/apply_ohos_patches.sh"
PERMS = ["create", "getattr", "open", "read", "unlink", "write"]
# Every fifo_file allow on appdat or an attribute holding it, from any source, in the policies T91 builds on: B'
# d05e51bd (main) and r12 da472de0 hold the same three (cil_closure.grants_on over their decompiles, route e6 / e7
# base.cil).  T91 adds exactly normal_hap -> appdat with PERMS; anything else on appdat's closure is a widening.
BASE_GRANTS = sorted([("installs", "hap_file_attr", p) for p in ("getattr", "setattr", "relabelfrom", "relabelto", "unlink", "rename")]
                     + [("storage_daemon", "data_file_attr", "getattr")]
                     + [("storage_daemon", "hap_file_attr", p) for p in ("read", "unlink", "rename")])
T91_GRANTS = sorted(BASE_GRANTS + [("normal_hap", "appdat", p) for p in PERMS])


def widening(cil):
    """(grants beyond T91_GRANTS, T91_GRANTS missing, conditional rules) of fifo_file on appdat's closure"""
    g, cond = cil_closure.grants_on(cil, "appdat", "fifo_file")
    return sorted(set(g) - set(T91_GRANTS)), sorted(set(T91_GRANTS) - set(g)), cond
failed = passed = 0
part_b = "ran"


def check(name, got, want):
    global failed, passed
    if got == want:
        passed += 1
        print("PASS %s" % name)
    else:
        failed += 1
        print("FAIL %s: got %r want %r" % (name, got, want))


# --- part A: the query on a synthetic policy -----------------------------------------------------------------------
CIL = """(typeattributeset outer (inner))
(typeattributeset inner (app_d other_d))
(typeattributeset files_attr (data_t))
(typeattributeset top_files (files_attr))
(allow outer top_files (fifo_file (read write)))
(allow app_d data_t (fifo_file (create)))
(allow app_d data_t (file (execute)))
(allow other_d data_t (fifo_file (unlink)))
(allow app_d unrelated_t (fifo_file (ioctl)))
(dontaudit inner files_attr (fifo_file (setattr)))
(allow app_d self (fifo_file (lock)))
(allow inner self (fifo_file (append)))
(booleanif fifo_enabled
    (true
        (allow app_d data_t (fifo_file (unlink)))
    )
)
(dontauditx inner files_attr (ioctl fifo_file (0x541b)))
(dontauditx app_d data_t (ioctl file (0x541b)))
"""
q = cil_closure.query(CIL, "app_d", "data_t", "fifo_file")
check("closure: the source through two attribute levels, the target through two",
      (q["source_types"], q["target_types"]), (["app_d", "inner", "outer"], ["data_t", "files_attr", "top_files"]))
check("query: allows of the class over both closures only (not another class, another source or target, self)",
      (q["allowed_perms"], len(q["allows"])), (["create", "read", "write"], 2))
check("query: a dontaudit over the closures is reported apart", q["dontaudits"], ["(dontaudit inner files_attr (fifo_file (setattr)))"])
check("query: an extended-permission dontaudit (dontauditx) over the closures is reported, another class's is not",
      q["dontauditxs"], ["(dontauditx inner files_attr (ioctl fifo_file (0x541b)))"])
check("query: a rule inside a booleanif branch is conditional, not an allowed permission",
      q["conditional"], ["(allow app_d data_t (fifo_file (unlink)))"])
# grants on a target's closure from any source: a widening to an attribute (or to another domain) is seen
WCIL = """(typeattributeset hap_domain (normal_hap other_hap))
(typeattributeset normal_hap_data_file_attr (appdat))
(typeattributeset hap_file_attr (normal_hap_data_file_attr))
(typeattributeset data_file_attr appdat)
(allow installs hap_file_attr (fifo_file (getattr setattr relabelfrom relabelto unlink rename)))
(allow storage_daemon data_file_attr (fifo_file (getattr)))
(allow storage_daemon hap_file_attr (fifo_file (read unlink rename)))
"""
RIGHT = "(allow normal_hap appdat (fifo_file (create open read write getattr unlink)))\n"
check("widening: the base three plus normal_hap -> appdat (a bare-member typeattributeset parsed): nothing extra or missing",
      widening(WCIL + RIGHT), ([], [], []))
check("widening: the six granted to hap_domain instead (Codex #259 mutant) is reported, and normal_hap's are missing",
      [len(x) for x in widening(WCIL + RIGHT.replace("allow normal_hap ", "allow hap_domain "))], [6, 6, 0])
check("widening: an extra grant through an attribute of appdat (other_hap on hap_file_attr) is reported",
      widening(WCIL + RIGHT + "(allow other_hap hap_file_attr (fifo_file (write)))\n")[0], [("other_hap", "hap_file_attr", "write")])
q = cil_closure.query(CIL, "app_d", "app_d", "fifo_file")
check("query: self (of the type or of an attribute holding it) applies when the target is the source itself",
      q["allowed_perms"], ["append", "lock"])

# --- part A: the source ---------------------------------------------------------------------------------------------
te = TE.read_text() if TE.exists() else ""
rules = [l.strip() for l in te.splitlines() if l.strip() and not l.lstrip().startswith("#")]
check("normal_hap.te holds exactly the one rule, the six inferred permissions",
      rules, ["allow normal_hap appdat:fifo_file { create open read write getattr unlink };"])
check("normal_hap.te says the set is inferred from Realm's FIFO use, not from captured AVCs",
      "INFERRED from Realm's FIFO use above, not from captured" in te, True)
# P3's copy loop: the one `for rel in` over literal ohos_policy/ paths (the others iterate arrays)
loops = [x for x in re.findall(r"\n    for rel in ([^\n]*); do\n", AOP.read_text()) if x.startswith("ohos_policy/")]
check("apply_ohos_patches.sh P3 copies zz_adapter_appdata/system/normal_hap.te",
      (len(loops), "ohos_policy/zz_adapter_appdata/system/normal_hap.te" in (loops[0].split() if loops else [])), (1, True))

# --- part B: the shipped binary policy -----------------------------------------------------------------------------
cp = os.environ.get("CHECKPOLICY") or shutil.which("checkpolicy")
if os.environ.get("CHECKPOLICY") and not os.access(os.environ["CHECKPOLICY"], os.X_OK):
    # asked for part B with a decompiler that is not there: a failure, not a skip
    check("CHECKPOLICY=%s is an executable" % os.environ["CHECKPOLICY"], False, True)
elif sys.platform != "linux" or not cp or not os.access(cp, os.X_OK):
    print("SKIP part B: the shipped policy.31 not decompiled (needs Linux and checkpolicy; set CHECKPOLICY)")
    part_b = "skipped"
else:
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "policy.cil"
        r = subprocess.run([cp, "-b", "-M", "-C", "-o", str(out), str(ROOT / "out/oh-service/policy.31")],
                           capture_output=True, text=True)
        if r.returncode != 0 or not out.exists() or out.stat().st_size == 0:
            check("checkpolicy decompiles out/oh-service/policy.31 into a non-empty CIL",
                  (r.returncode, out.exists() and out.stat().st_size > 0), (0, True))
        else:
            q = cil_closure.query(out.read_text(), "normal_hap", "appdat", "fifo_file")
            print("closure: source %s, target %s" % (q["source_types"], q["target_types"]))
            check("shipped policy: normal_hap -> appdat fifo_file allows exactly the six", q["allowed_perms"], PERMS)
            check("shipped policy: no dontaudit / dontauditx over normal_hap -> appdat fifo_file",
                  (q["dontaudits"], q["dontauditxs"]), ([], []))
            check("shipped policy: the six are unconditional (no booleanif allow / dontaudit for the pair)",
                  [l for l in q["conditional"] if l.startswith(("(allow ", "(dontaudit"))], [])
            check("shipped policy: fifo_file grants on appdat's closure from every source = the base's three + "
                  "normal_hap's six (no widening to hap_domain, domain or any other source)",
                  widening(out.read_text()), ([], [], []))

print("passed=%d failed=%d" % (passed, failed))
print("host_t91_realm_fifo_policy_test: %s" % ("FAIL" if failed else
                                                "PASS (part B skipped)" if part_b == "skipped" else "PASS"))
sys.exit(1 if failed else 0)
