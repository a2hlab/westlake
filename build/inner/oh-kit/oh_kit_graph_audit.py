#!/usr/bin/env python3
"""oh_kit_graph_audit.py - completeness audit of one liboh_kit_* module
against the OH product build graph (driven by oh_kit_graph_audit.sh).

Read-only towards production: it reads the record file written by the
module's compile script in shim record mode, the OH Ninja graph and native
objects under ~/oh/out/<product>, the module's origin.txt and the production
liboh_kit_*.so; it writes only below --out (and --sandbox for --compile).

Checks (report.md / report.json in --out):
  1 tu        compile-unit coverage: kit TUs vs objects of the native targets
              that compile the same sources (targets found by reverse lookup)
  2 params    per-TU define / include / notable-flag differences
  3 deps      native link dependencies vs the kit's -l list
  4 exports   symbols exported by the native library AND defined by the
              matched native objects, missing from the kit .so
  5 drift     origin.txt baseline vs the current OH tree / generated files
  6 odr       headers staged by this kit and by another kit with different bytes
  7 compile   (--compile) native-only TUs compiled in the sandbox

Exit: 0 = done (no strict findings), 1 = strict findings, 2 = audit error.
Ninja parser derived from poc/oh_kit_battery_graph/extract_graph.py.
"""
import argparse
import collections
import concurrent.futures
import fnmatch
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

SEP = "\x1f"
MUSL_DEFINES = {"__MUSL__", "_LIBCPP_HAS_MUSL_LIBC", "__BUILD_LINUX_WITH_CLANG"}
# Native shared library -> oh-kit module (extended per kit in the exempt file).
LIB_MAP = {
    "libutils.z.so": "utils", "libsec_shared.z.so": "utils", "libhilog.so": "hilog",
    "libhilog_base.so": "hilog_base", "libsamgr_proxy.z.so": "samgr",
    "libipc_single.z.so": "ipc", "libipc_core.z.so": "ipc",
    "libeventhandler.z.so": "eventhandler", "libsurface.z.so": "surface",
    "libbegetutil.z.so": "begetutil", "libaccesstoken_sdk.z.so": "accesstoken",
}
RUNTIME_LIBS = {"libc.so", "libc++.so", "libc++_shared.so", "libm.so", "libdl.so"}
NOTABLE = [
    ("std", re.compile(r"^-std=(.+)$")),
    ("exceptions", re.compile(r"^-f(no-)?exceptions$")),
    ("rtti", re.compile(r"^-f(no-)?rtti$")),
    ("visibility", re.compile(r"^-fvisibility=(.+)$")),
    ("char", re.compile(r"^-f(un)?signed-char$")),
    ("short_enums", re.compile(r"^-f(no-)?short-enums$")),
]
HDR_SUFFIX = (".h", ".hpp", ".hh", ".inl", ".inc", ".tcc")


# ---------------------------------------------------------------- ninja ----
def _logical_lines(path):
    text = re.sub(r"\$\r?\n[ \t]*", "", path.read_text(errors="surrogateescape"))
    return text.splitlines()


def _expand(value, variables):
    esc = {" ": "\x01", ":": "\x02", "$": "\x03"}
    for k, m in esc.items():
        value = value.replace("$" + k, m)

    def sub(mt):
        return variables.get(mt.group(1) or mt.group(2), "")

    for _ in range(20):
        new = re.sub(r"\$\{([^}]+)\}|\$([A-Za-z_][A-Za-z_0-9]*)", sub, value)
        if new == value:
            break
        value = new
    for k, m in esc.items():
        value = value.replace(m, k)
    return value


def parse_fragment(path):
    """Edges of one GN-generated Ninja fragment (rule/pool/default lines skipped)."""
    variables, edges, cur = {}, [], None
    for line in _logical_lines(path):
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        if line.startswith("build "):
            m = re.fullmatch(r"build (.+?): ([^ ]+)(?: (.*))?", line)
            if not m:
                continue
            outs, rule, ins = m.groups()
            cur = {"outputs": shlex.split(_expand(outs, variables)), "rule": rule,
                   "inputs": shlex.split(_expand(ins or "", variables)),
                   "variables": dict(variables), "fragment": str(path)}
            edges.append(cur)
        elif re.match(r"\s*[A-Za-z_][A-Za-z_0-9]*\s*=", line):
            k, _, v = s.partition("=")
            scope = cur["variables"] if line[0].isspace() and cur else variables
            scope[k.strip()] = _expand(v.lstrip(), scope)
        else:
            cur = None if not line[0].isspace() else cur
    return edges


def explicit_inputs(edge):
    ins = edge["inputs"]
    for mark in ("|", "||"):
        if mark in ins:
            ins = ins[:ins.index(mark)]
    return ins


def is_compile(rule):
    return rule in ("cc", "cxx") or rule.endswith("_cc") or rule.endswith("_cxx")


def is_solink(rule):
    return rule == "solink" or rule.endswith("_solink")


def is_alink(rule):
    return rule == "alink" or rule.endswith("_alink")


# ---------------------------------------------------------------- paths ----
class Norm:
    def __init__(self, a):
        self.sandbox = str(Path(a.sandbox).resolve())
        self.adapter = str(Path(a.adapter_root).resolve())
        self.oh = str(Path(a.oh_root).resolve())
        self.gen = self.oh + "/out/" + a.product + "/gen"
        self.kitroot = self.adapter + "/src/framework/oh-kit"

    @staticmethod
    def _tree(rest):
        if rest.startswith("gen/"):
            return "gen:" + rest[4:]
        if rest.startswith("gen-idl/"):
            return "genidl:" + rest[8:]
        return "oh:" + rest

    def key(self, p):
        p = os.path.normpath(p)
        m = re.match(re.escape(self.sandbox) + r"/src-[^/]+/?(.*)$", p)
        if m:
            return self._tree(m.group(1))
        m = re.match(re.escape(self.kitroot) + r"/[^/]+/pristine/?(.*)$", p)
        if m:
            return self._tree(m.group(1))
        if p == self.gen or p.startswith(self.gen + "/"):
            return "gen:" + p[len(self.gen) + 1:]
        if p.startswith(self.oh + "/"):
            return "oh:" + p[len(self.oh) + 1:]
        if p.startswith(self.adapter + "/"):
            return "adapter:" + p[len(self.adapter) + 1:]
        return "other:" + p


def md5(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def nm_symbols(nm, files, dynamic=False):
    """Defined symbols, libc++ inline namespace normalised (std::__h -> std::__1).
    For objects (dynamic=False) only STRONG globals count (T/D/B/R): weak or
    COMDAT definitions (template instances, header inlines, vtables, guard
    variables) are emitted by every includer and are no API of that TU."""
    out = set()
    files = [str(f) for f in files if Path(f).is_file()]
    for i in range(0, len(files), 200):
        cmd = [nm, "--defined-only", "-P"] + (["-D"] if dynamic else ["-g"])
        r = subprocess.run(cmd + files[i:i + 200], capture_output=True, text=True)
        for line in r.stdout.splitlines():
            f = line.split()
            if len(f) < 2 or f[0].endswith(":") or line.endswith(":"):
                continue
            if not dynamic and f[1] not in ("T", "D", "B", "R"):
                continue
            out.add(f[0].replace("St3__h", "St3__1"))
    return out


def matches(item, patterns):
    return any(fnmatch.fnmatchcase(item, p) for p in patterns)


# ---------------------------------------------------------------- audit ----
def main():
    ap = argparse.ArgumentParser()
    for opt in ("kit", "record", "sandbox", "adapter-root", "oh-root", "product", "prod-out",
                "nm", "out", "exempt", "cflags-base", "cxxflags-base"):
        ap.add_argument("--" + opt, required=opt not in ("cflags-base", "cxxflags-base"))
    ap.add_argument("--compile", action="store_true")
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("--jobs", type=int, default=max(2, (os.cpu_count() or 4) - 2))
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    nz = Norm(a)
    ohout = Path(a.oh_root) / "out" / a.product
    exempt_all = json.loads(Path(a.exempt).read_text()) if Path(a.exempt).is_file() else {}
    ex = exempt_all.get(a.kit, {})
    lib_map = dict(LIB_MAP, **exempt_all.get("_library_mapping", {}), **ex.get("library_mapping", {}))
    rep = {"kit": a.kit, "checks": {}, "strict_findings": []}

    # --- 0. record ---------------------------------------------------------
    kit_tus, links = {}, []
    for line in Path(a.record).read_text(errors="surrogateescape").splitlines():
        parts = line.split("\t")
        if parts[0] == "C" and len(parts) >= 4:
            kit_tus[nz.key(parts[2])] = {"tool": parts[1], "src": parts[2],
                                         "flags": [f for f in parts[3].split(SEP) if f]}
        elif parts[0] == "L" and len(parts) >= 3:
            links.append({"soname": parts[1], "args": [f for f in (parts[3] if len(parts) > 3 else "").split(SEP) if f]})
    if not kit_tus or not links:
        print("record has no compile or link entry", file=sys.stderr)
        return 2
    soname = links[-1]["soname"]
    kit_so = Path(a.prod_out) / soname
    rep["soname"], rep["kit_tus"] = soname, len(kit_tus)

    # --- 1. native compile edges for the kit sources ------------------------
    pats = set()
    for k in kit_tus:
        if k.startswith("oh:"):
            pats.add("../../" + k[3:])
        elif k.startswith("gen:"):
            pats.add("gen/" + k[4:])
    patf = out / "patterns.txt"
    patf.write_text("\n".join(sorted(pats)) + "\n")
    parsed = set()
    compile_by_obj, link_edges = {}, []

    def src_key(edge):
        return nz.key(str(ohout / edge["inputs"][0])) if edge["inputs"] else ""

    def grep_parse(patterns, tag):
        """Parse every not-yet-parsed fragment that mentions one of the patterns.
        GN source_sets compile in one fragment and link in another, so objects
        and archives are followed across fragments by their paths."""
        patterns = sorted(set(patterns))
        if not patterns:
            return
        pf = out / f"patterns_{tag}.txt"
        pf.write_text("\n".join(patterns) + "\n")
        r = subprocess.run(["grep", "-rlF", "--include=*.ninja", "-f", str(pf), "obj"],
                           cwd=ohout, capture_output=True, text=True)
        for f in sorted(set(r.stdout.split()) - parsed):
            parsed.add(f)
            for e in parse_fragment(ohout / f):
                if is_compile(e["rule"]):
                    for o in e["outputs"]:
                        compile_by_obj.setdefault(o, e)
                elif is_solink(e["rule"]) or is_alink(e["rule"]):
                    link_edges.append(e)

    grep_parse(pats, "src")                                     # compile edges of kit sources
    kit_objs = [o for o, e in compile_by_obj.items() if src_key(e) in kit_tus]
    grep_parse(kit_objs, "obj")                                 # link edges consuming them
    grep_parse([o for e in link_edges if is_alink(e["rule"]) for o in e["outputs"]], "ar")
    all_link_objs = {i for e in link_edges for i in explicit_inputs(e) if i.endswith(".o")}
    grep_parse([o for o in all_link_objs if o not in compile_by_obj], "rest")   # producers of the other objects
    archive_objs = {o: [i for i in explicit_inputs(e) if i.endswith(".o")]
                    for e in link_edges if is_alink(e["rule"]) for o in e["outputs"]}
    targets = {}
    for e in link_edges:
        if not is_solink(e["rule"]):
            continue
        name = next((o for o in e["outputs"] if ".so" in o and not o.endswith(".TOC")), e["outputs"][0])
        objs = [i for i in explicit_inputs(e) if i.endswith(".o")]
        for i in explicit_inputs(e):
            objs += archive_objs.get(i, [])
        targets[name] = {"edge": e, "objs": objs}
    for e in link_edges:   # archives nobody links: still a target
        if is_alink(e["rule"]) and not any(e["outputs"][0] in explicit_inputs(t["edge"]) for t in targets.values()):
            targets[e["outputs"][0]] = {"edge": e, "objs": archive_objs[e["outputs"][0]]}
    for t in targets.values():
        t["srcs"] = {}
        for o in t["objs"]:
            ce = compile_by_obj.get(o)
            if ce:
                t["srcs"][src_key(ce)] = (o, ce)
    ignore_t = ex.get("ignore_targets", {})
    remaining, selected = set(kit_tus), []
    while True:
        best = max(((n, len(remaining & set(t["srcs"]))) for n, t in targets.items() if n not in ignore_t),
                   key=lambda x: x[1], default=(None, 0))
        if best[1] == 0:
            break
        selected.append(best[0])
        remaining -= set(targets[best[0]]["srcs"])
    tu_edge = {}
    for n in selected:
        for k, (o, ce) in targets[n]["srcs"].items():
            if k in kit_tus and k not in tu_edge:
                tu_edge[k] = {"target": n, "object": o, "edge": ce}
    matched = sorted(tu_edge)
    kit_only = sorted(set(kit_tus) - set(tu_edge))
    native_only = []
    for n in selected:
        for k, (o, ce) in sorted(targets[n]["srcs"].items()):
            if k not in kit_tus:
                native_only.append({"target": n, "source": k, "object": o})
    nat_ok = ex.get("native_only_ok", {})
    cur_ok = ex.get("kit_only_ok", {})
    no_unexempt = [x for x in native_only if not matches(x["source"], nat_ok)]
    ko_unexempt = [k for k in kit_only if not k.startswith(("adapter:", "genidl:")) and not matches(k, cur_ok)]
    rep["checks"]["tu"] = {
        "targets": [{"target": n, "objects": len(targets[n]["objs"]),
                     "kit_covered": sum(1 for k in targets[n]["srcs"] if k in kit_tus)} for n in selected],
        "candidate_targets": len(targets), "matched": len(matched),
        "kit_only": kit_only, "native_only": native_only,
        "native_only_unexempted": len(no_unexempt), "kit_only_unexempted": ko_unexempt}
    if no_unexempt:
        rep["strict_findings"].append(f"tu: {len(no_unexempt)} native-only TU(s) not exempted")
    if ko_unexempt:
        rep["strict_findings"].append(f"tu: {len(ko_unexempt)} kit-only OH TU(s) with no native compile edge, not exempted")

    # --- 2. parameters ------------------------------------------------------
    def defs_of(tokens):
        d = {}
        it = iter(tokens)
        for t in it:
            if t in ("-D", "-U"):
                t = t + next(it, "")
            if t.startswith("-D"):
                n, _, v = t[2:].partition("=")
                d[n] = v
            elif t.startswith("-U"):
                d[t[2:]] = None
        return d

    def notable(tokens):
        res = {}
        for name, rx in NOTABLE:
            for t in tokens:
                if rx.match(t):
                    res[name] = t
        return res

    def_ok = ex.get("define_ok", {})
    nd_cnt, kd_cnt, vd_cnt, inc_cnt, flag_cnt = (collections.Counter() for _ in range(5))
    per_tu = []
    for k in matched:
        e = tu_edge[k]["edge"]["variables"]
        nflags = shlex.split(e.get("defines", ""))
        ndefs = {n: v for n, v in defs_of(nflags).items() if n not in MUSL_DEFINES}
        kdefs = defs_of(kit_tus[k]["flags"])
        ninc = []
        for f in shlex.split(e.get("include_dirs", "")):
            p = os.path.normpath(str(ohout / f[2:])) if f.startswith("-I") else ""
            if not p or p == nz.oh or p == nz.gen or "third_party/musl" in p:
                continue
            ninc.append(nz.key(p))
        kinc = {nz.key(f[2:]) for f in kit_tus[k]["flags"] if f.startswith("-I")}
        nd = sorted(n for n in ndefs if n not in kdefs)
        kd = sorted(n for n in kdefs if n not in ndefs)
        vd = sorted(n for n in ndefs if n in kdefs and ndefs[n] != kdefs[n])
        mi = [i for i in dict.fromkeys(ninc) if i not in kinc]
        nn = notable(shlex.split(e.get("cflags", "")) + shlex.split(e.get("cflags_cc", "")))
        kn = notable(kit_tus[k]["flags"])
        fd = {c: [nn.get(c), kn.get(c)] for c in set(nn) | set(kn) if nn.get(c) != kn.get(c)}
        for n in nd: nd_cnt[n] += 1
        for n in kd: kd_cnt[n] += 1
        for n in vd: vd_cnt[n] += 1
        for i in mi: inc_cnt[i] += 1
        for c, v in fd.items(): flag_cnt[f"{c}: native {v[0]} / kit {v[1]}"] += 1
        per_tu.append({"tu": k, "native_only_defines": nd, "kit_only_defines": kd,
                       "value_diff": {n: [ndefs[n], kdefs[n]] for n in vd},
                       "native_only_includes": mi, "flags": fd})
    unexempt_defs = sorted(n for n in set(nd_cnt) | set(vd_cnt) if not matches(n, def_ok))
    rep["checks"]["params"] = {"native_only_defines": nd_cnt.most_common(), "kit_only_defines": kd_cnt.most_common(),
                               "value_diff_defines": vd_cnt.most_common(),
                               "native_only_includes": inc_cnt.most_common(60),
                               "flag_diffs": flag_cnt.most_common(), "unexempted_defines": unexempt_defs}
    if unexempt_defs:
        rep["strict_findings"].append(f"params: {len(unexempt_defs)} native define(s) missing or valued differently, not exempted")

    # --- 3. dependencies ----------------------------------------------------
    kit_l = sorted({x[2:] for x in links[-1]["args"] if x.startswith("-l")})
    deps = {"mapped": {}, "unmapped": [], "kit_link": kit_l}
    for n in selected:
        e = targets[n]["edge"]
        if not is_solink(e["rule"]):
            continue
        libs = {Path(i).name for i in explicit_inputs(e) if ".so" in Path(i).name and not i.endswith(".TOC")}
        libs |= {Path(i[:-4]).name for i in explicit_inputs(e) if i.endswith(".so.TOC")}
        libs |= {"lib" + x[2:] + ".so" for x in shlex.split(e["variables"].get("libs", "")) if x.startswith("-l")}
        for lib in sorted(libs - RUNTIME_LIBS):
            if lib in lib_map:
                deps["mapped"][lib] = lib_map[lib]
            elif lib not in deps["unmapped"]:
                deps["unmapped"].append(lib)
    deps["mapped_missing_in_kit"] = sorted({m for m in deps["mapped"].values() if m not in {x.replace("oh_kit_", "") for x in kit_l}})
    rep["checks"]["deps"] = deps

    # --- 4. exports -----------------------------------------------------------
    exp = {"native_libs": [], "kit_so": str(kit_so)}
    if kit_so.is_file():
        kit_dyn = nm_symbols(a.nm, [kit_so], dynamic=True)
        exp_ok = ex.get("export_ok", {})
        missing_all = []
        for n in selected:
            nso = ohout / n
            if not nso.is_file() or not is_solink(targets[n]["edge"]["rule"]):
                continue
            objs = [ohout / tu_edge[k]["object"] for k in matched if tu_edge[k]["target"] == n]
            cand = nm_symbols(a.nm, [nso], dynamic=True) & nm_symbols(a.nm, objs)
            miss = sorted(s for s in cand - kit_dyn if not matches(s, exp_ok))
            exp["native_libs"].append({"lib": n, "candidates": len(cand), "missing": len(miss)})
            missing_all += miss
        exp["missing"] = missing_all
        if missing_all:
            rep["strict_findings"].append(f"exports: {len(missing_all)} symbol(s) exported natively from matched TUs but absent from {soname}")
    else:
        exp["error"] = "production kit .so not found"
    rep["checks"]["exports"] = exp

    # --- 5. drift -------------------------------------------------------------
    kitdir = Path(a.adapter_root) / "src/framework/oh-kit" / a.kit
    if a.kit == "cutils":
        kitdir = Path(a.adapter_root) / "src/framework/oh-kit/cutils"
    drift = {"changed": [], "missing": [], "vendored": 0, "same": 0}
    origin = kitdir / "origin.txt"
    if origin.is_file():
        for line in origin.read_text(errors="replace").splitlines():
            m = re.match(r"^([0-9a-f]{32})\s+\*?(.+)$", line)
            if not m:
                continue
            h, rel = m.groups()
            if rel.startswith("gen-idl/"):
                drift["vendored"] += 1
                continue
            src = ohout / "gen" / rel[4:] if rel.startswith("gen/") else Path(a.oh_root) / rel
            if not src.is_file():
                drift["missing"].append(rel)
            elif md5(src) != h:
                drift["changed"].append(rel)
            else:
                drift["same"] += 1
    drift_ok = ex.get("drift_ok", {})
    dun = [x for x in drift["changed"] + drift["missing"] if not matches(x, drift_ok)]
    rep["checks"]["drift"] = drift
    if dun:
        rep["strict_findings"].append(f"drift: {len(dun)} pristine file(s) differ from or are missing in the OH tree")

    # --- 6. odr ---------------------------------------------------------------
    sb = Path(a.sandbox)
    mine = sb / ("src-" + soname[len("liboh_kit_"):-3]) if soname.startswith("liboh_kit_") else None
    if not (mine and mine.is_dir()):
        mine = sb / ("src-" + a.kit)
    odr = []
    if mine.is_dir():
        others = [d for d in sb.glob("src-*") if d.is_dir() and d != mine]
        for h in mine.rglob("*"):
            if not (h.is_file() and h.name.endswith(HDR_SUFFIX)):
                continue
            rel = h.relative_to(mine)
            for d in others:
                o = d / rel
                if o.is_file() and o.stat().st_size and md5(o) != md5(h):
                    odr.append({"header": str(rel), "other": d.name[4:]})
    odr_ok = ex.get("odr_ok", {})
    oun = [x for x in odr if not matches(x["header"], odr_ok)]
    rep["checks"]["odr"] = {"differing": odr, "unexempted": len(oun)}
    if oun:
        rep["strict_findings"].append(f"odr: {len(oun)} header(s) staged with different bytes by another kit")

    # --- 7. compile (optional) ------------------------------------------------
    if a.compile and native_only:
        base_c = Path(a.cflags_base).read_text().split(SEP) if a.cflags_base else []
        base_x = Path(a.cxxflags_base).read_text().split(SEP) if a.cxxflags_base else []
        tool = next(iter(kit_tus.values()))["tool"]
        cxx = tool if tool.endswith("++") else tool + "++"
        cc = cxx[:-2]
        cdir = sb / "compile" / a.kit
        cdir.mkdir(parents=True, exist_ok=True)

        def one(i, item):
            ce = compile_by_obj[item["object"]]
            v = ce["variables"]
            src = str(ohout / ce["inputs"][0])
            fl = [f for f in shlex.split(v.get("defines", "")) if f[2:].split("=")[0] not in MUSL_DEFINES]
            for f in shlex.split(v.get("include_dirs", "")):
                p = os.path.normpath(str(ohout / f[2:]))
                if p != nz.oh and p != nz.gen and "third_party/musl" not in p and os.path.isdir(p):
                    fl.append("-I" + p)
            is_c = src.endswith(".c")
            cmd = [cc if is_c else cxx] + [x for x in (base_c if is_c else base_x) if x] + fl + \
                  ["-fno-short-enums", "-c", src, "-o", str(cdir / f"{i}.o")]
            r = subprocess.run(cmd, capture_output=True, text=True)
            err = next((l for l in r.stderr.splitlines() if "error:" in l), "")
            return {"source": item["source"], "ok": r.returncode == 0, "error": err[:240]}

        with concurrent.futures.ThreadPoolExecutor(a.jobs) as pool:
            res = list(pool.map(lambda p: one(*p), enumerate(native_only)))
        sig = collections.Counter(re.sub(r"^.*?error: ", "", r["error"]) for r in res if not r["ok"])
        rep["checks"]["compile"] = {"tried": len(res), "ok": sum(r["ok"] for r in res),
                                    "failed": [r for r in res if not r["ok"]], "signatures": sig.most_common(25)}

    # --- report ---------------------------------------------------------------
    (out / "report.json").write_text(json.dumps(rep, indent=1, ensure_ascii=False, default=str))
    c = rep["checks"]
    L = [f"# oh-kit graph audit: {a.kit} ({soname})", "",
         f"kit TUs {len(kit_tus)}; matched to native {len(matched)}; native-only {len(native_only)} "
         f"(unexempted {len(no_unexempt)}); kit-only {len(kit_only)}", ""]
    L.append("## 1 native targets (greedy cover of the kit TUs)")
    L += [f"- {t['target']}: {t['kit_covered']}/{t['objects']} objects covered by the kit" for t in c["tu"]["targets"]] or ["- none found"]
    L.append("\n## 1a native-only TUs (in the selected targets, not compiled by the kit)")
    L += [f"- {x['source']}  [{x['target']}]" + ("" if not matches(x["source"], nat_ok) else "  (exempt)") for x in native_only] or ["- none"]
    L.append("\n## 1b kit-only TUs (no native compile edge in the selected targets)")
    L += [f"- {k}" + ("  (adapter / vendored)" if k.startswith(("adapter:", "genidl:")) else "") for k in kit_only] or ["- none"]
    L.append("\n## 2 defines in native edges, absent from the kit build (TU count)")
    L += [f"- {n}: {cnt}/{len(matched)}" + ("  (exempt)" if matches(n, def_ok) else "") for n, cnt in nd_cnt.most_common()] or ["- none"]
    L.append("\n## 2a defines with different values (TU count)")
    L += [f"- {n}: {cnt}" for n, cnt in vd_cnt.most_common()] or ["- none"]
    L.append("\n## 2b defines only in the kit build (TU count)")
    L += [f"- {n}: {cnt}" for n, cnt in kd_cnt.most_common()] or ["- none"]
    L.append("\n## 2c notable flag differences (TU count)")
    L += [f"- {n}: {cnt}" for n, cnt in flag_cnt.most_common()] or ["- none"]
    L.append("\n## 2d native include dirs not on the kit include path (top 30)")
    L += [f"- {n}: {cnt}" for n, cnt in inc_cnt.most_common(30)] or ["- none"]
    L.append("\n## 3 dependencies")
    L.append(f"- kit links: {', '.join(kit_l) or '-'}")
    L += [f"- native {k} -> oh_kit_{v}" for k, v in deps["mapped"].items()]
    L.append(f"- mapped but not linked by the kit: {', '.join(deps['mapped_missing_in_kit']) or '-'}")
    L.append(f"- unmapped native libs: {', '.join(deps['unmapped']) or '-'}")
    L.append("\n## 4 exports")
    if "error" in exp:
        L.append(f"- {exp['error']}")
    L += [f"- {x['lib']}: {x['candidates']} candidate symbols, {x['missing']} missing in the kit" for x in exp.get("native_libs", [])]
    L += [f"  - {s}" for s in exp.get("missing", [])[:80]]
    L.append("\n## 5 pristine drift vs OH tree")
    L.append(f"- same {drift['same']}, changed {len(drift['changed'])}, missing {len(drift['missing'])}, vendored gen-idl {drift['vendored']}")
    L += [f"  - changed {x}" for x in drift["changed"][:60]] + [f"  - missing {x}" for x in drift["missing"][:60]]
    L.append("\n## 6 headers staged with different bytes by another kit")
    L += [f"- {x['header']}  (vs {x['other']})" for x in odr[:80]] or ["- none"]
    if "compile" in c:
        cc_ = c["compile"]
        L.append(f"\n## 7 native-only TUs compiled in the sandbox: {cc_['ok']}/{cc_['tried']} ok")
        L += [f"- {cnt} x {s}" for s, cnt in cc_["signatures"]]
    L.append("\n## strict findings")
    L += [f"- {s}" for s in rep["strict_findings"]] or ["- none"]
    (out / "report.md").write_text("\n".join(L) + "\n")
    print(f"{a.kit}: tu {len(matched)}/{len(kit_tus)} native-only {len(native_only)} kit-only {len(kit_only)} "
          f"defs {len(unexempt_defs)} exports-missing {len(exp.get('missing', []))} drift {len(dun)} odr {len(oun)}"
          f" -> {'FINDINGS' if rep['strict_findings'] else 'clean'}")
    return 1 if (a.strict and rep["strict_findings"]) else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # audit error, not a finding
        import traceback
        traceback.print_exc()
        sys.exit(2)
