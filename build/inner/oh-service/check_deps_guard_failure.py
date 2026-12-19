"""Recognize the recorded OH 7.0.0.39 post-link deps_guard exit."""

import re
import sys
from pathlib import Path

ANSI = re.compile(r"\x1b\[[0-9;]*m")
NINJA = re.compile(r"\[OHOS INFO\] \[NINJA\] \[(\d+)/(\d+)\] (.+)")
OBJECT_DIRS = r"(?:(?!\.{1,2}/)[A-Za-z0-9_.+-]+/)*"
NINJA_OBJECT = re.compile(rf"(?:CC|CXX) ({OBJECT_DIRS}obj/{OBJECT_DIRS}[A-Za-z0-9_.+-]+\.o)")
NINJA_DIRECTORY = re.compile(r"^(?:\[OHOS INFO\] +\[NINJA\] +)?ninja: Entering directory `[^\n]*'$")
NINJA_DIAGNOSTIC = re.compile(r"\bninja: (?:fatal|error):", re.I)
NINJA_DONE = re.compile(r"\[OHOS INFO\] +The run time for _ninja is \d+(?:\.\d+)? s")
OH_SUCCESS_TAIL = (
    r"(?:\n\[OHOS INFO\] +Cost Time: +\d+:\d{2}:\d{2}(?:\.\d+)?)?"
    r"\n=====build  successful====="
    r"(?:\n\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\n\+{40})?"
    # The sealed full stdout capture also includes these wrapper lines.
    r"(?:\n\[INFO\] +OH build\.sh rc=0"
    r"\n\[INFO\] +No current error\.log is available\. Checking the captured build transcript\.)?\Z"
)
ERROR_PREFIX = "[OHOS ERROR]"
GN_NINJA_ERROR = re.compile(
    r"^(?:\[OHOS (?:ERROR|INFO)\] +\[NINJA\] +(?:\[\d+/\d+\] +)?)?(?:ninja: )?fatal:|"
    r"^(?:\[OHOS (?:ERROR|INFO)\] +)?(?:\[NINJA\] +)?(?:\[\d+/\d+\] +)?"
    r"ninja: build stopped(?:[.:]|$)|"
    r"^(?:\[OHOS (?:ERROR|INFO)\] +)?(?:\[GN\] +)?ERROR at\s+|"
    r"\bFAILED:|ninja: .*(?:error|failed|interrupted)|\[(?:GN|NINJA)\].*\bERROR\b", re.I
)
FOOTER = "=====build  error====="
TRACE = (
    r"Traceback \(most recent call last\):",
    r'File ".*/build/hb/containers/status\.py", line \d+, in wrapper',
    r"return func\(\*args, \*\*kwargs\)",
    r"\^+",
    r'File ".*/build/hb/resolver/interface/args_resolver_interface\.py", line \d+, in resolve_arg',
    r"return resolve_function\(target_arg, module\)",
    r"\^+",
    r'File ".*/build/hb/resolver/build_args_resolver\.py", line \d+, in resolve_deps_guard',
    r"deps_guard\(config\.out_path, config\.target_cpu\)",
    r'File ".*/developtools/integration_verification/tools/deps_guard/deps_guard\.py", line \d+, in deps_guard',
    r"_deps_guard_module\(out_path, args\)",
    r'File ".*/developtools/integration_verification/tools/deps_guard/deps_guard\.py", line \d+, in _deps_guard_module',
    r'raise Exception\("ERROR: deps_guard failed\."\)',
    r"Exception: ERROR: deps_guard failed\.",
    r"Code: +0000",
    r"Reason: +ERROR: deps_guard failed\.",
    r"Error Type: +UNKNOWN ERROR TYPE",
    r"Description: +NO DESCRIPTION",
    r"Solution: +NO SOLUTION",
)


def diagnostic_text(line, progress):
    # HB can prefix both a compile action and a real diagnostic with [n/m].
    # Hide only a complete, single-object compilation record from error scans.
    if not progress:
        return line
    compile_action = NINJA_OBJECT.fullmatch(progress[3])
    if not compile_action:
        return line
    finished, total = int(progress[1]), int(progress[2])
    if not 0 < finished <= total:
        return line
    return line[:progress.start(3) + compile_action.start(1)]


def gn_ninja_failed(line):
    return GN_NINJA_ERROR.search(line) or (
        not NINJA_DIRECTORY.fullmatch(line) and NINJA_DIAGNOSTIC.search(line)
    )


def linked_outputs(lines):
    for raw in lines:
        progress = NINJA.fullmatch(ANSI.sub("", raw).strip())
        if progress and progress[3].startswith("SOLINK "):
            yield progress[3].removeprefix("SOLINK ")


def check(lines, targets):
    lines = [line for line in (ANSI.sub("", raw).strip() for raw in lines) if line]
    if not targets or not all(targets) or lines[-1:] != [FOOTER] or lines.count(FOOTER) != 1:
        return False

    completion = [i for i, line in enumerate(lines) if NINJA_DONE.fullmatch(line)]
    errors = [i for i, line in enumerate(lines) if line.startswith(ERROR_PREFIX)]
    if len(completion) != 1 or not errors or completion[0] >= errors[0]:
        return False
    ninja_end = completion[0]
    if not any(line.startswith("[OHOS INFO] [POSTBUILD]") for line in lines[ninja_end + 1:errors[0]]):
        return False
    if any(not line.startswith(ERROR_PREFIX) for line in lines[errors[0]:errors[-1] + 1]):
        return False
    payload = [lines[i][len(ERROR_PREFIX):].strip() for i in errors]
    payload = [line for line in payload if line]
    if len(payload) != len(TRACE) or not all(
        re.fullmatch(pattern, line) for pattern, line in zip(TRACE, payload)
    ):
        return False

    # The observed post-trace lines are buffered deps_guard output.
    if any(not line.startswith(("****", "[NOT ALLOWED]", "Please refer to:"))
           for line in lines[errors[-1] + 1:-1]):
        return False

    links = set()
    last = None
    for i, line in enumerate(lines):
        if line.startswith(ERROR_PREFIX):
            continue
        progress = NINJA.fullmatch(line)
        diagnostic = diagnostic_text(line, progress)
        if gn_ninja_failed(diagnostic):
            return False
        if (last is not None or i > ninja_end) and re.search(
            r"\b(?:error|fatal):|Traceback|\[.*ERROR.*\]", diagnostic, re.I
        ):
            return False
        if progress:
            if i >= ninja_end:
                return False
            last = progress
            action = progress[3]
            if action.startswith("SOLINK "):
                links.add(action.removeprefix("SOLINK "))
    # hb's progress lines usually stop one short of ninja's edge total ([110/111]
    # in the recorded nhA run): the last edge is not printed.  The completion line
    # and the SOLINK of every requested target are the evidence that ninja ran.
    return last is not None and set(targets) <= links


if __name__ == "__main__":
    raw = Path(sys.argv[1]).read_text(encoding="utf-8")
    args = sys.argv[2:]
    records = raw.splitlines()
    if (len(args) == 2 and args[0] == "--links") or args[:1] == ["--deps-guard-links"]:
        lines = [line for line in (ANSI.sub("", raw_line).strip() for raw_line in records) if line]
        ninja_end = -1
        last_progress = -1
        for index, line in enumerate(lines):
            if NINJA_DONE.fullmatch(line):
                ninja_end = index
            progress = NINJA.fullmatch(line)
            if progress:
                last_progress = index
            if gn_ninja_failed(diagnostic_text(line, None if ninja_end >= 0 else progress)):
                sys.exit("Current OH transcript contains a GN/Ninja failure.")
        if args[0] == "--links":
            product = re.escape(args[1])
            success = r"(?:^|\n)\[OHOS INFO\] +" + product + r" build success" + OH_SUCCESS_TAIL
            if (not raw.endswith("\n") or FOOTER in lines or ninja_end < 0 or ninja_end <= last_progress
                    or not re.search(success, "\n".join(lines[ninja_end + 1:]))):
                sys.exit("Current OH transcript is incomplete or missing an OH build success marker.")
        elif not raw.endswith("\n") or not check(records, args[1:]):
            sys.exit(1)
        print("\n".join(linked_outputs(records)))
        sys.exit(0)
    sys.exit(0 if raw.endswith("\n") and check(records, args) else 1)
