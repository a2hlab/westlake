#!/bin/bash
# === GUARD: internal helper, do not invoke directly ===
if [ "${BUILD_INNER_INVOKED}" != "1" ]; then
    echo "[GUARD] $(basename "$0") is an internal helper — invoked by compile_selinux_policy.sh" >&2
    echo "[GUARD] Escape hatch (debug only): BUILD_INNER_INVOKED=1 bash $(basename "$0")" >&2
    exit 2
fi
# === END GUARD ===
# ============================================================================
# selinux_lost_rules.sh — the "no factory rule lost" gate of
# compile_selinux_policy.sh (R-OH-003), as a separate, host-tested helper.
# ============================================================================
#
# usage: selinux_lost_rules.sh BASELINE_CIL NEW_CIL OUTDIR [FACTORY_POLICY]
#   FACTORY_POLICY = the binary BASELINE_CIL was decompiled from; the known
#   gaps apply only when its sha256 is the one selinux_lost_rules.known names.
#   Both CILs are `checkpolicy -b -M -C` decompilations.  Every allow-family
#   rule is split into one line per permission and every typeattributeset into
#   one line per member, so a rule that only lost a permission, or an attribute
#   that only lost a member, counts as lost.  Writes OUTDIR/baseline.lines,
#   new.lines, lost_factory.txt (baseline lines absent from NEW), added.txt,
#   lost_known.txt (lost lines listed in selinux_lost_rules.known) and
#   lost_unexplained.txt (lost lines that are not).
# exit 0  no baseline line lost, or only lines of selinux_lost_rules.known
#      1  lines lost that the known file does not list (lost_unexplained.txt)
#      2  the gate could not decide: missing input, the splitter failed, a
#         split produced no lines, a CIL has booleanif blocks, or the known
#         file is missing, malformed or not the pinned one.  An undecidable
#         gate is a failure, never a pass.
#
# KNOWN GAPS (2026-11-24, R-OH-006)
# ----------------------------------
# The factory policy was built on ECS from a selinux_adapter revision the
# cluster does not have, so every full-source build here loses the same 8
# lines.  selinux_lost_rules.known lists them, exact line + reason, for that
# factory policy only (its sha256 is in the file); its own sha256 is pinned
# below, so the list changes only with this script.  Exact lines
# only (no patterns); a listed line that is no longer lost is named on stderr
# so the entry can be dropped.
#   allowx (ioctl) rules compare as whole lines: an added ioctl number in the same
#   rule shows as the old line lost (a false failure, never a false pass).
#
# WHY A SEPARATE FILE, AND WHY POSIX AWK (2026-11-24)
# ----------------------------------------------------
# The splitter used to be inline and used gawk's three-argument match(s, re, m).
# mawk (the default awk on Debian/Ubuntu) rejects that with a
# syntax error; the error went to stderr, the pipe `awk | sort -u` hid awk's
# status, both .lines files came out empty, and the gate logged
# "0 factory lines, 0 added, 0 lost" and passed.  A rebuild that really lost 7
# rules passed it that way.  The splitter below uses only POSIX awk (two-argument
# match, RSTART/RLENGTH, substr, split), runs as its own command whose status is
# checked, and an empty result fails.  AWK may name another awk (host test).
# ============================================================================
set -u

AWK="${AWK:-awk}"
KNOWN="$(cd "$(dirname "$0")" && pwd)/selinux_lost_rules.known"
KNOWN_SHA256=2fac4462170669d81e5ef6cc3ebda2a8930811142a3125c0bf5e51e4c0c6c1b3

if [ $# -ne 3 ] && [ $# -ne 4 ]; then
    echo "usage: $(basename "$0") BASELINE_CIL NEW_CIL OUTDIR [FACTORY_POLICY]" >&2
    exit 2
fi
BASE_CIL="$1" NEW_CIL="$2" OUTDIR="$3" FACTORY_POLICY="${4-}"
for f in "$BASE_CIL" "$NEW_CIL"; do
    # Empty means no statement at all: a file of blank lines passes -s but
    # compares nothing.  grep rc 1 = no non-blank line, 2 = unreadable.
    grep -q '[^[:space:]]' "$f" 2>/dev/null
    rc=$?
    [ "$rc" -eq 0 ] || { echo "lost-rule gate: missing, empty or blank CIL (grep rc=$rc): $f" >&2; exit 2; }
done
mkdir -p "$OUTDIR" || exit 2
# Conditional rules: the split is per line, so a permission moved between two
# booleanif branches would compare equal.  OH's policy has no booleans; refuse
# rather than compare wrongly if one ever appears.
for f in "$BASE_CIL" "$NEW_CIL"; do
    grep -q '^(booleanif' "$f"
    rc=$?
    if [ "$rc" -eq 0 ]; then
        echo "lost-rule gate: $f has booleanif blocks, which this comparison does not model" >&2
        exit 2
    elif [ "$rc" -ne 1 ]; then
        echo "lost-rule gate: cannot scan $f for booleanif (grep rc=$rc)" >&2
        exit 2
    fi
done

# One statement per line; allow-family rules one permission per line,
# typeattributeset one member per line.  Exit status = awk's.
split_cil() {  # $1 = CIL file, $2 = output (sorted, unique)
    local raw="$2.raw"
    "$AWK" '
    /^\((allow|auditallow|dontaudit|neverallow|allowx) / {
        # trailing "(class (p1 p2 ...)))"
        if (match($0, /\([a-z_0-9]+ \([^()]*\)\)\)$/)) {
            head = substr($0, 1, RSTART - 1)
            body = substr($0, RSTART + 1, RLENGTH - 4)          # "class (p1 p2 ..."
            sp = index(body, " (")
            cls = substr(body, 1, sp - 1)
            n = split(substr(body, sp + 2), ps, " ")
            for (i = 1; i <= n; i++) print head "(" cls " (" ps[i] ")))"
            next
        }
    }
    /^\(typeattributeset [^ ]+ \(.*\)\)$/ {
        rest = substr($0, 19)                                     # after "(typeattributeset "
        sp = index(rest, " (")
        name = substr(rest, 1, sp - 1)
        n = split(substr(rest, sp + 2, length(rest) - sp - 3), ts, " ")
        for (i = 1; i <= n; i++) print "(typeattributeset " name " (" ts[i] "))"
        next
    }
    { print }' "$1" > "$raw" || { echo "lost-rule gate: $AWK failed on $1" >&2; rm -f "$raw"; return 2; }
    LC_ALL=C sort -u "$raw" > "$2" || { rm -f "$raw"; return 2; }
    rm -f "$raw"
    [ -s "$2" ] || { echo "lost-rule gate: no lines split from $1" >&2; return 2; }
}

split_cil "$BASE_CIL" "$OUTDIR/baseline.lines" || exit 2
split_cil "$NEW_CIL"  "$OUTDIR/new.lines"      || exit 2
LC_ALL=C comm -23 "$OUTDIR/baseline.lines" "$OUTDIR/new.lines" > "$OUTDIR/lost_factory.txt" || exit 2
LC_ALL=C comm -13 "$OUTDIR/baseline.lines" "$OUTDIR/new.lines" > "$OUTDIR/added.txt" || exit 2

# The known gaps: the pinned file, copied once (hashed and parsed from the copy),
# read line by line in the shell (no awk).  They apply only to the factory
# policy the file names: any other FACTORY_POLICY, or none, excuses nothing.
: > "$OUTDIR/known.sorted" || exit 2
cp "$KNOWN" "$OUTDIR/known.copy" 2>/dev/null || {
    echo "lost-rule gate: $KNOWN is missing or unreadable" >&2; exit 2; }
if command -v sha256sum >/dev/null 2>&1; then
    got=$(sha256sum < "$OUTDIR/known.copy") || got=""
elif command -v shasum >/dev/null 2>&1; then
    got=$(shasum -a 256 < "$OUTDIR/known.copy") || got=""
else
    echo "lost-rule gate: no sha256sum or shasum to check $KNOWN" >&2; exit 2
fi
got=${got%% *}
[ "$got" = "$KNOWN_SHA256" ] || {
    echo "lost-rule gate: $KNOWN is not the pinned one (sha256 '${got}', want $KNOWN_SHA256)" >&2; exit 2; }
# bash's read drops NUL bytes: a list holding one is refused, not read around.
nb=$(wc -c < "$OUTDIR/known.copy") && nn=$(tr -d '\000' < "$OUTDIR/known.copy" | wc -c) || {
    echo "lost-rule gate: cannot measure $KNOWN" >&2; exit 2; }
[ "$nb" -eq "$nn" ] || { echo "lost-rule gate: $KNOWN contains NUL bytes" >&2; exit 2; }
# One balanced top-level form: "(" ... ")" whose depth reaches 0 only at the end.
one_form() {
    local s="$1" i c d=0 n=${#1}
    for ((i = 0; i < n; i++)); do
        c=${s:i:1}
        case "$c" in
            '(') d=$((d + 1)) ;;
            ')') d=$((d - 1)); [ "$d" -ge 0 ] || return 1
                 [ "$d" -gt 0 ] || [ "$i" -eq $((n - 1)) ] || return 1 ;;
        esac
    done
    [ "$d" -eq 0 ]
}
TAB=$'\t'
SHAPE='^\([a-z_]+ [^ ].*\)$'
: > "$OUTDIR/known.lines" || exit 2
n=0 factory=""
while IFS= read -r l || [ -n "$l" ]; do
    n=$((n + 1))
    case "$l" in ''|'#'*) continue ;; esac
    line=${l%%"$TAB"*} reason=${l#*"$TAB"}
    if [ "$line" = "$l" ] || [ -z "$reason" ] || [ "$reason" != "${reason#*"$TAB"}" ]; then
        echo "lost-rule gate: $KNOWN:$n is not 'exact line<TAB>reason'" >&2; exit 2
    fi
    if [ "$line" = factory ]; then
        [ -z "$factory" ] && [[ "$reason" =~ ^[0-9a-f]{64}$ ]] || {
            echo "lost-rule gate: $KNOWN:$n: one 'factory<TAB>sha256' line, 64 hex digits" >&2; exit 2; }
        factory=$reason
        continue
    fi
    # A split line: one "(keyword operand ...)" form.
    if ! [[ "$line" =~ $SHAPE ]] || ! one_form "$line"; then
        echo "lost-rule gate: $KNOWN:$n is not a split CIL line: $line" >&2; exit 2
    fi
    printf '%s\n' "$line" >> "$OUTDIR/known.lines" || exit 2
done < "$OUTDIR/known.copy" || exit 2
[ -n "$factory" ] || { echo "lost-rule gate: $KNOWN names no factory policy" >&2; exit 2; }
# The list is checked whole before deciding whether it applies.
LC_ALL=C sort "$OUTDIR/known.lines" > "$OUTDIR/known.sorted" || exit 2
dups=$(LC_ALL=C uniq -d "$OUTDIR/known.sorted") || { echo "lost-rule gate: uniq failed" >&2; exit 2; }
[ -z "$dups" ] || { echo "lost-rule gate: $KNOWN lists a line twice" >&2; exit 2; }
if [ -z "$FACTORY_POLICY" ]; then
    echo "lost-rule gate: notice: no factory policy given; $(basename "$KNOWN") does not apply" >&2
    : > "$OUTDIR/known.lines" || exit 2
else
    if command -v sha256sum >/dev/null 2>&1; then
        fgot=$(sha256sum < "$FACTORY_POLICY") || fgot=""
    else
        fgot=$(shasum -a 256 < "$FACTORY_POLICY") || fgot=""
    fi
    fgot=${fgot%% *}
    [ -n "$fgot" ] || { echo "lost-rule gate: cannot hash $FACTORY_POLICY" >&2; exit 2; }
    if [ "$fgot" != "$factory" ]; then
        echo "lost-rule gate: notice: factory policy $fgot is not $factory; $(basename "$KNOWN") does not apply" >&2
        : > "$OUTDIR/known.lines" || exit 2
    fi
fi
LC_ALL=C sort "$OUTDIR/known.lines" > "$OUTDIR/known.sorted" || exit 2
LC_ALL=C comm -12 "$OUTDIR/lost_factory.txt" "$OUTDIR/known.sorted" > "$OUTDIR/lost_known.txt" || exit 2
LC_ALL=C comm -23 "$OUTDIR/lost_factory.txt" "$OUTDIR/known.sorted" > "$OUTDIR/lost_unexplained.txt" || exit 2
LC_ALL=C comm -13 "$OUTDIR/lost_factory.txt" "$OUTDIR/known.sorted" > "$OUTDIR/known_not_lost.txt" || exit 2
rm -f "$OUTDIR/known.lines" "$OUTDIR/known.sorted" "$OUTDIR/known.copy"
if [ -s "$OUTDIR/known_not_lost.txt" ]; then
    echo "lost-rule gate: notice: $(wc -l < "$OUTDIR/known_not_lost.txt" | tr -d ' ') line(s) of $(basename "$KNOWN") are not lost any more; drop them from it:" >&2
    sed 's/^/    /' "$OUTDIR/known_not_lost.txt" >&2
fi
[ -s "$OUTDIR/lost_unexplained.txt" ] && exit 1
exit 0
