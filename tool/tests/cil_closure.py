#!/usr/bin/env python3
"""Attribute-closure query over a decompiled SELinux policy (checkpolicy -b -M -C output, CIL).

closure(t) = t plus every attribute that contains t, directly or through other attributes (typeattributeset lines).
query(cil, src, tgt, cls) lists the allow / dontaudit / auditallow lines of class cls whose source is in closure(src)
and whose target is in closure(tgt) -- the rule set that decides whether src may use cls on objects of type tgt
(C760's query for T91: normal_hap -> appdat fifo_file).  Only top-level statements count; a rule inside a booleanif
branch (indented in checkpolicy's output) holds only while its boolean says so, and is listed apart as conditional.
Run: python3 tool/tests/cil_closure.py POLICY.cil SOURCE_TYPE TARGET_TYPE CLASS   (prints JSON)
"""
import json
import re
import sys

TAS = re.compile(r"^\(typeattributeset ([^ ()]+) (?:\(([^()]*)\)|([^ ()]+))\)$")   # (members ...) or one bare member
RULE = re.compile(r"^\((allow|dontaudit|auditallow) ([^ ()]+) ([^ ()]+) \(([^ ()]+) \(([^()]*)\)\)\)$")
# extended-permission rules: (allowx|dontauditx|auditallowx S T (ioctl|nlmsg CLASS (...)))
RULEX = re.compile(r"^\((allowx|dontauditx|auditallowx) ([^ ()]+) ([^ ()]+) \(([^ ()]+) ([^ ()]+) ")


def members(cil):
    """{attribute: set of direct members} from the flat typeattributeset lines checkpolicy emits"""
    m = {}
    for line in cil.splitlines():
        x = TAS.match(line.strip())
        if x:
            m.setdefault(x.group(1), set()).update((x.group(2) or x.group(3)).split())
    return m


def closure(cil_members, t):
    """t and every attribute that holds t, transitively"""
    out, todo = {t}, [t]
    while todo:
        cur = todo.pop()
        for attr, mem in cil_members.items():
            if cur in mem and attr not in out:
                out.add(attr)
                todo.append(attr)
    return out


def query(cil, src, tgt, cls):
    mem = members(cil)
    sc, tc = closure(mem, src), closure(mem, tgt)
    rules = {"allow": [], "dontaudit": [], "auditallow": [], "allowx": [], "dontauditx": [], "auditallowx": []}
    conditional = []
    for line in cil.splitlines():
        x = RULE.match(line.strip())
        if not x:
            xx = RULEX.match(line.strip())
            if xx and xx.group(5) == cls:   # an xperm rule: kind, source, target, xperm kind, class
                s, t = xx.group(2), xx.group(3)
                if t == "self":
                    t = tgt if tgt == src else None
                if s in sc and t in tc:
                    (conditional if line[:1].isspace() else rules[xx.group(1)]).append(line.strip())
            continue
        if x.group(4) != cls:
            continue
        s, t = x.group(2), x.group(3)
        if t == "self":   # each subject type on itself: applies to a query whose target is its source
            t = tgt if tgt == src else None
        if s in sc and t in tc:
            if line[:1].isspace():   # inside a booleanif / tunableif branch
                conditional.append(line.strip())
            else:
                rules[x.group(1)].append(line.strip())
    perms = sorted({p for l in rules["allow"] for p in RULE.match(l).group(5).split()})
    return {"source": src, "target": tgt, "class": cls, "source_types": sorted(sc), "target_types": sorted(tc),
            "allows": rules["allow"], "dontaudits": rules["dontaudit"], "auditallows": rules["auditallow"],
            "allowxs": rules["allowx"], "dontauditxs": rules["dontauditx"], "auditallowxs": rules["auditallowx"],
            "conditional": conditional,
            "allowed_perms": perms}


def grants_on(cil, tgt, cls):
    """Every allow of class cls on tgt or an attribute holding it, from ANY source: (sorted (source, target, perm)
    tuples of the unconditional rules, the conditional rule lines).  A widening (the same perms to hap_domain, domain,
    another app domain) shows up here, where a query of one source pair cannot see it."""
    tc = closure(members(cil), tgt)
    grants, conditional = set(), []
    for line in cil.splitlines():
        x = RULE.match(line.strip())
        if not x or x.group(1) != "allow" or x.group(4) != cls or x.group(3) not in tc:
            continue
        if line[:1].isspace():
            conditional.append(line.strip())
        else:
            grants.update((x.group(2), x.group(3), p) for p in x.group(5).split())
    return sorted(grants), conditional


if __name__ == "__main__":
    if len(sys.argv) != 5:
        sys.exit(__doc__)
    print(json.dumps(query(open(sys.argv[1]).read(), *sys.argv[2:5]), indent=1))
