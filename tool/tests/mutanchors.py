"""Mutation anchors: every mutant of a host test must still find the text it edits (T194, 2026-11-27).

A mutant whose anchor text matches 0 or 2+ times in its target is reported BADPAT -- but only in the test's own
`--selftest-mutations` mode, which neither main-green (run_host_suite.py runs every test without it) nor proc_check
(check 5 reads only the PR's in-diff MUTANTS) runs.  So a refactor of the code under test could silently disarm the
mutants guarding it (the T194 census on main 86ffcbae: 5 anchors, e.g. three disarmed by 16a89207 in a .cpp the tests
never changed for).

The count can only be taken by the test itself, on the text it really mutates: tests mutate repo files, the AOSP tree,
their own source, slices cut by brace-matching, dicts of texts keyed by name, or run functions (census: 17 table
names, 20 entry shapes).  So each wired test calls check() at the place its mutation loop already counts the anchor
(call() for a function-style mutant), and with NH_MUT_ANCHORS_ONLY=1 its `--selftest-mutations` mode runs the loop
for the counts only: no baseline, no mutant runs, every mutant counted (no early exit), then done() ends the process.

Protocol (what run_host_suite.py's anchors pass reads): one line per mutant
    MUTANT-ANCHOR OK|BAD <count>/1 <name>[ :: <detail>]
(every anchor exactly once: OK is always 1/1) and one final line
    MUTANT-ANCHORS-END rows=<n> bad=<m> declared=<d>
where d is the number of rows the test's own tables call for (done(declared)): exit 0 iff n > 0, m == 0 and n == d,
so a loop that counted only some mutants fails (K37 C522 r1).  A test that cannot run here exits SKIP_RC with its SKIP line as usual (hostreq).
Outside anchors-only mode check() and call() only answer (no output), so a test's ordinary mutation run is unchanged.
"""
import ast
import os
import sys

ENV = "NH_MUT_ANCHORS_ONLY"
_rows = []


def only():
    """True in anchors-only mode: the test must skip its baseline and every mutant run, and count each anchor."""
    return os.environ.get(ENV) == "1"


def _record(name, ok, shown, detail=""):
    _rows.append((name, ok))
    if only():
        print("MUTANT-ANCHOR %s %s %s%s" % ("OK " if ok else "BAD", shown, " ".join(str(name).split()),
                                           (" :: " + " ".join(detail.split())) if detail else ""), flush=True)
    return ok


def check(name, text, old):
    """True iff the anchor `old` occurs exactly once in `text`, the text the mutant edits."""
    n = text.count(old) if isinstance(text, str) and isinstance(old, str) else -1
    return _record(name, n == 1, "%d/1" % n)


def require(name, ok, what):
    """A mutant whose anchor is not a text (a table key, a fixture entry): ok says it is still there."""
    return _record(name, bool(ok), "1/1" if ok else "0/1", what)


def call(name, fn, text):
    """A function-style mutant: fn(text) -> the mutated text.  Its anchors are the fn's own index()/search calls, so
    a ValueError (an anchor gone) or an unchanged text is BAD.  Returns the mutated text, or None when BAD."""
    try:
        t = fn(text)
    except (ValueError, IndexError, AttributeError) as e:
        _record(name, False, "0/1", "%s: %s" % (type(e).__name__, str(e)[:80]))
        return None
    ok = isinstance(t, str) and t != text
    _record(name, ok, "1/1" if ok else "0/1", "" if ok else "the function changed nothing")
    return t if ok else None


def once(text, part, what="site"):
    """The index of `part` in `text`, where it must occur exactly once (ValueError otherwise, which call() reports BAD):
    the removal and insertion sites of a function-style (moving) mutant -- with an insertion site gone, a move would
    only delete (K37 C522 r2)."""
    n = text.count(part) if isinstance(text, str) and isinstance(part, str) else -1
    if n != 1:
        raise ValueError("%s found %d times (want exactly 1): %r" % (what, n, str(part)[:60]))
    return text.index(part)


_GROW = ("append", "extend", "insert")
_CHANGE = _GROW + ("remove", "pop", "clear", "sort", "reverse", "__setitem__", "__delitem__", "__iadd__")


def span(text, start, end, what="block"):
    """(a, b): the block from `start` (each exactly once) up to `end` (exactly once), with start strictly before end
    (ValueError otherwise -- reversed bounds would cut the wrong text: K37 rule-18)."""
    a, b = once(text, start, what + " start"), once(text, end, what + " end")
    if a >= b:
        raise ValueError("%s: its start (%d) is not before its end (%d)" % (what, a, b))
    return a, b


def apply_in_order(text, sites, what="edit"):
    """text with each (before, after) of sites applied in order, each `before` found exactly once in the text as the
    edits before it left it (ValueError otherwise: an earlier edit must not erase or double a later site)."""
    for i, (before, after) in enumerate(sites, 1):
        once(text, before, "%s %d" % (what, i))
        text = text.replace(before, after, 1)
    return text


def table_of(path, name):
    """The top-level table `name` of the file at path, for a test that defines it only after its (slow) module-level
    checks: anchors-only mode evaluates, in file order, the table's assignment and every later top-level change to it
    (`name += [...]`, `name.append / extend / insert(...)`), with no builtins, seeing only the file's top-level
    constants that are literals (e.g. a string a few entries add to, or .replace() on).  Nothing else of the file runs.
    Any other change to the table at the top level (a subscript or attribute store, a del, a rebinding inside a block,
    remove / pop / sort ...), or a table that needs more than literals, raises: the anchors pass then fails, visibly --
    the declared count is never one taken before the table was complete (K37 C522 r2)."""
    tree = ast.parse(open(path).read())
    ns, val = {}, None

    def ev(expr):
        return eval(compile(ast.Expression(expr), path, "eval"), {"__builtins__": {}}, ns)
    for st in tree.body:
        if isinstance(st, ast.Assign) and len(st.targets) == 1 and isinstance(st.targets[0], ast.Name):
            if st.targets[0].id == name:
                val = ns[name] = ev(st.value)
                continue
            try:
                ns[st.targets[0].id] = ast.literal_eval(st.value)
            except ValueError:
                pass
            continue
        if val is not None and isinstance(st, ast.AugAssign) and isinstance(st.target, ast.Name) \
                and st.target.id == name and isinstance(st.op, ast.Add):
            val = ns[name] = val + ev(st.value)
            continue
        c = st.value if isinstance(st, ast.Expr) else None
        if val is not None and isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute) \
                and isinstance(c.func.value, ast.Name) and c.func.value.id == name and c.func.attr in _GROW and not c.keywords:
            getattr(val, c.func.attr)(*[ev(a) for a in c.args])
            continue
        if isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        for n in ast.walk(st):
            if (isinstance(n, ast.Name) and n.id == name and isinstance(n.ctx, (ast.Store, ast.Del))) \
                    or (isinstance(n, (ast.Subscript, ast.Attribute)) and isinstance(n.ctx, (ast.Store, ast.Del))
                        and isinstance(n.value, ast.Name) and n.value.id == name) \
                    or (isinstance(n, ast.Attribute) and n.attr in _CHANGE and isinstance(n.value, ast.Name)
                        and n.value.id == name):
                raise ValueError("%s line %d changes %s in a way table_of cannot follow" % (path, st.lineno, name))
    if val is None:
        raise ValueError("no top-level %s in %s" % (name, path))
    return val


def done(declared):
    """End of the mutation loop: in anchors-only mode print the summary and exit; otherwise return.  declared: the
    number of rows the test's tables call for, computed from the tables (not from the rows printed)."""
    if not only():
        return
    bad = sum(1 for _, ok in _rows if not ok)
    print("MUTANT-ANCHORS-END rows=%d bad=%d declared=%d" % (len(_rows), bad, declared), flush=True)
    sys.exit(0 if _rows and not bad and len(_rows) == declared else 1)
