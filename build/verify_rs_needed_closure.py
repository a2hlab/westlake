"""Check per-ELF symbol reachability in the sealed RenderScript closure."""

from collections import defaultdict
from pathlib import Path
import re
import subprocess
import sys


def read_elf(path):
    output = subprocess.check_output(["readelf", "-W", "-d", "--dyn-syms", path], text=True)
    needed = re.findall(r"\(NEEDED\).*?\[(.*?)\]", output)
    exports, imports = set(), set()
    for bind, visibility, index, name in re.findall(
        r"^\s*\d+:\s+\S+\s+\S+\s+.+?\s+(GLOBAL|WEAK|UNIQUE)\s+"
        r"(DEFAULT|PROTECTED|HIDDEN|INTERNAL)\s+(\S+)\s+(\S+)", output, re.M
    ):
        # G2 compares symbol names. Loader version and namespace policy are
        # separate from the DT_NEEDED reachability contract.
        name = name.split("@", 1)[0]
        if index == "UND":
            if bind != "WEAK":
                imports.add(name)
        elif visibility in {"DEFAULT", "PROTECTED"}:
            exports.add(name)
    return needed, exports, imports


def reachable(root, graph):
    visited, pending = set(), [root]
    while pending:
        item = pending.pop()
        if item not in visited:
            visited.add(item)
            pending.extend(graph[item])
    return visited


def main(linker, snapshot, files):
    providers = defaultdict(set)
    for path in files:
        providers[path.name].add(path.resolve(strict=True))
    # Bionic supplies this name from linker64. Disregard any NDK linker stub.
    providers["ld-android.so"] = {linker}
    graph, exports, imports = {}, {}, {}
    pending = sorted(path.resolve(strict=True) for path in snapshot.glob("*.so"))
    while pending:
        item = pending.pop()
        if item in graph:
            continue
        needed, exports[item], imports[item] = read_elf(item)
        children = []
        for name in needed:
            matches = providers[name]
            if len(matches) != 1:
                print(f"[closure] L2 PROVIDER: {item.name} needs {name}, found {len(matches)}")
                return 1
            children.extend(matches)
        graph[item] = children
        pending.extend(children)
    failed = False
    for item in sorted(graph):
        scope = reachable(item, graph)
        consumer_exports = set().union(*(exports[path] for path in scope))
        for symbol in sorted(imports[item] - consumer_exports):
            print(f"[closure] L2 UNRESOLVED: {symbol}  (imported by {item.name})")
            failed = True
    return int(failed)


if __name__ == "__main__":
    linker, snapshot, *files = map(Path, sys.argv[1:])
    sys.exit(main(linker, snapshot, files))
