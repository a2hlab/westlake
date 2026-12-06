#!/usr/bin/env bash
# Host test for check_bcp_stub_xor.sh's class extraction (PR #35 review R5).
# A jar whose entry names / dex descriptors hold bytes that are not valid UTF-8
# must still yield every class name when the caller's locale is UTF-8.  On macOS
# the BSD grep / sed / tr used to drop or stop on such lines (the check then
# under-counted and passed); GNU tools do not fail this way, so on Linux this
# test passes with or without the fix -- run it on a BSD-tool host to see it bite.
# Usage: bash tool/tests/host_bcp_xor_locale_test.sh   (exit 0 = PASS)
set -u
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SCRIPT="$ROOT/build/inner/aosp_fwk/check_bcp_stub_xor.sh"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
pass=0; fail=0
ok()  { echo "PASS  $1"; pass=$((pass+1)); }
bad() { echo "FAIL  $1"; fail=$((fail+1)); }

# 1. A jar with three .class entries, one named with the bytes FF FE, plus an
#    (empty) classes.dex so the dex branch runs.  Python writes the names as
#    ASCII placeholders and the bytes are patched in afterwards (the zip CRC
#    covers file data only, so the archive stays valid).
python3 - "$T/t.jar" <<'PY' || { echo "FAIL  could not build the test jar"; exit 1; }
import sys, zipfile
p = sys.argv[1]
with zipfile.ZipFile(p, "w") as z:
    for n in ("a/One.class", "a/QQ.class", "b/Three.class", "classes.dex", "META-INF/x.txt"):
        z.writestr(n, b"x")
d = open(p, "rb").read()
assert d.count(b"a/QQ.class") == 2          # local header + central directory
open(p, "wb").write(d.replace(b"a/QQ.class", b"a/\xff\xfe.class"))
PY
# 2. A stand-in dexdump: one descriptor line with FF FE, one plain.  Stand-ins
#    print what `dexdump -f` prints around the descriptors (the "Opened" line and
#    the class_defs_size header per dex) because the extractor reconciles them.
cat > "$T/dexdump" <<'SH'
#!/bin/sh
printf "Opened '%s:classes.dex', DEX version '039'\nclass_defs_size     : 2\n" "$2"
printf "  Class descriptor  : 'Lc/Plain;'\n  Class descriptor  : 'Lc/\377\376;'\n"
SH
chmod +x "$T/dexdump"

# 3. The function under test and its helpers, taken from the script itself (no
#    copy to drift).
fn=$(sed -n '/^all_zero() {/,/^}/p; /^is_count() /p; /^nlines() {/,/^}/p; /^jar_class_names() {/,/^}/p' "$SCRIPT")
[ -n "$fn" ] && ok "jar_class_names() found in check_bcp_stub_xor.sh" || bad "jar_class_names() not found in check_bcp_stub_xor.sh"
eval "$fn"

for loc in en_US.UTF-8 C.UTF-8 C; do
    out=$(LC_ALL=$loc LANG=$loc jar_class_names "$T/t.jar" "$T/dexdump" 2>"$T/err")
    n=$(printf '%s\n' "$out" | grep -c .)
    [ "$n" = 5 ] && ok "LC_ALL=$loc: 5 class names (3 entries + 2 descriptors)" \
                 || bad "LC_ALL=$loc: $n class names, want 5; stderr: $(head -c 200 "$T/err")"
    # The entry has no UTF-8 flag: its name comes back as the stored bytes FF FE.
    printf '%s\n' "$out" | LC_ALL=C grep -q $'^a\.\xff\xfe$' && ok "LC_ALL=$loc: non-UTF-8 entry name kept as its bytes" \
                 || bad "LC_ALL=$loc: non-UTF-8 entry name lost or changed"
    printf '%s\n' "$out" | LC_ALL=C grep -q $'^c\.\xff\xfe$' && ok "LC_ALL=$loc: non-UTF-8 dex descriptor kept" \
                 || bad "LC_ALL=$loc: non-UTF-8 dex descriptor lost"
    [ -s "$T/err" ] && bad "LC_ALL=$loc: stderr not empty" || ok "LC_ALL=$loc: no errors on stderr"
done
# 4. Cross-path cases (PR #36 review N1/N3): the SAME class seen as a .class entry
#    and as a dex descriptor must come out as the same bytes, or the XOR check
#    cannot see the duplicate; two DIFFERENT non-ASCII names must stay distinct.
#    Names are given as hex so the test does not depend on this file's encoding.
cross_jar() {  # cross_jar <jar> <utf8-flag 0|1> <entry-name-hex>...
    # flag 1: zipfile writes the UTF-8 name and sets the UTF-8 flag itself.
    # flag 0: zipfile would re-encode a non-ASCII name as UTF-8 (and set the flag),
    # so write an ASCII placeholder of the same length and patch the raw bytes in.
    python3 - "$@" <<'PY'
import sys, zipfile
p, utf8, names = sys.argv[1], sys.argv[2] == "1", [bytes.fromhex(h) for h in sys.argv[3:]]
with zipfile.ZipFile(p, "w") as z:
    for i, n in enumerate(names):
        z.writestr(n.decode("utf-8") if utf8 else ("%c" % (65 + i)) * len(n), b"x")
    z.writestr("classes.dex", b"x")
if not utf8:
    d = open(p, "rb").read()
    for i, n in enumerate(names):
        ph = (b"%c" % (65 + i)) * len(n)
        assert d.count(ph) == 2, ph            # local header + central directory
        d = d.replace(ph, n)
    open(p, "wb").write(d)
PY
}
cross_dexdump() {  # cross_dexdump <script> <descriptor-hex>...
    python3 - "$@" <<'PY'
import sys
out = b"Opened '%s:classes.dex', DEX version '039'\nclass_defs_size     : %d\n" % (b"x", len(sys.argv) - 2)
out += b"".join(b"  Class descriptor  : 'L" + bytes.fromhex(h) + b";'\n" for h in sys.argv[2:])
open(sys.argv[1], "wb").write(b"#!/bin/sh\ncat <<'EOF'\n" + out + b"EOF\n")
PY
    chmod +x "$1"
}
same_case() {  # same_case <label> <utf8-flag> <path-hex e.g. 612fc3a9 for a/é>
    local label=$1 flag=$2 hex=$3
    cross_jar "$T/x.jar" "$flag" "${hex}2e636c617373"
    cross_dexdump "$T/xdump" "$hex"
    for loc in en_US.UTF-8 C.UTF-8 C; do
        out=$(LC_ALL=$loc LANG=$loc jar_class_names "$T/x.jar" "$T/xdump" 2>"$T/err")
        n=$(printf '%s\n' "$out" | grep -c .); u=$(printf '%s\n' "$out" | LC_ALL=C sort -u | grep -c .)
        [ "$n" = 2 ] && [ "$u" = 1 ] && ok "LC_ALL=$loc $label: entry and dex descriptor give the same bytes" \
            || bad "LC_ALL=$loc $label: $n lines, $u distinct (want 2 lines, 1 distinct): $(printf '%s' "$out" | od -An -c | tr -s ' ' | head -c 160)"
    done
}
same_case "a/é (UTF-8 flag)"   1 612fc3a9
same_case "a/中 (UTF-8 flag)"   1 612fe4b8ad
same_case "a/FF FE (no flag)"  0 612ffffe
# Distinct names stay distinct: a/é and a/è as two entries, no dex.
cross_jar "$T/y.jar" 1 612fc3a92e636c617373 612fc3a82e636c617373
printf '#!/bin/sh\necho "Opened x:classes.dex"; echo "class_defs_size     : 0"\n' > "$T/ydump"; chmod +x "$T/ydump"
u=$(LC_ALL=en_US.UTF-8 jar_class_names "$T/y.jar" "$T/ydump" | LC_ALL=C sort -u | grep -c .)
[ "$u" = 2 ] && ok "a/é and a/è stay two distinct classes" || bad "a/é and a/è: $u distinct, want 2"
# A failing dexdump makes the extractor fail (N2), not return a short list -- by
# the function's own check, without the caller's pipefail (PR #36 review F1).
printf '#!/bin/sh\necho "  Class descriptor  : '"'"'La/Partial;'"'"'"\nexit 3\n' > "$T/faildump"; chmod +x "$T/faildump"
( set +o pipefail; jar_class_names "$T/x.jar" "$T/faildump" > /dev/null 2>&1 ) && bad "failing dexdump not reported" \
    || ok "failing dexdump -> jar_class_names fails (no pipefail in the caller)"
# dexdump output cut short with exit 0 (PR #46 review F2): fewer descriptors than the
# headers announce, or fewer dex files opened than the jar has, fails the jar.
printf '#!/bin/sh\necho "Opened x:classes.dex"; echo "class_defs_size     : 2"\necho "  Class descriptor  : '"'"'La/One;'"'"'"\n' > "$T/shortdump"; chmod +x "$T/shortdump"
( set +o pipefail; jar_class_names "$T/x.jar" "$T/shortdump" > /dev/null 2>"$T/err" ) && bad "truncated dexdump output not reported" \
    || { grep -q "1 dex not matching its header" "$T/err" && ok "dexdump output shorter than class_defs_size -> fails" \
         || bad "truncated dexdump: wrong message: $(head -c 200 "$T/err")"; }
python3 - "$T/two.jar" <<'PY'
import sys, zipfile
with zipfile.ZipFile(sys.argv[1], "w") as z:
    for n in ("classes.dex", "classes2.dex"):
        z.writestr(n, b"x")
PY
cross_dexdump "$T/onedex" 612f4f6e65      # one dex opened, its header and descriptor agree
( set +o pipefail; jar_class_names "$T/two.jar" "$T/onedex" > /dev/null 2>"$T/err" ) && bad "unread second dex not reported" \
    || { grep -q "1 of 2 dex opened" "$T/err" && ok "dexdump reads 1 of 2 classes*.dex -> fails" \
         || bad "unread dex: wrong message: $(head -c 200 "$T/err")"; }
# A descriptor before the first "Opened" line belongs to no dex: it fails even
# when every dex agrees with its header.
{ printf '#!/bin/sh\necho "  Class descriptor  : '"'"'Lz/Stray;'"'"'"\n'; sed -n '2,$p' "$T/onedex"; } > "$T/straydump"; chmod +x "$T/straydump"
( set +o pipefail; jar_class_names "$T/x.jar" "$T/straydump" > /dev/null 2>"$T/err" ) && bad "descriptor outside any dex not reported" \
    || { grep -q "1 of 1 dex opened, 0 dex not matching its header, 1 line(s) outside any dex" "$T/err" && ok "descriptor before the first dex -> fails" \
         || bad "stray descriptor: wrong message: $(head -c 200 "$T/err")"; }

# 5. End to end (PR #36 review F1, PR #49 review F1): the whole script on a fresh
#    synthetic ADAPTER_ROOT per case -- kBootClasspath, registry and jars as given,
#    and a stand-in dexdump at the path the script uses that replays the `-f`
#    output written for each jar (shell builtins only, so fault injection on cat
#    or grep below never hits the stand-in itself).  Every verdict is covered:
#    clean (rc 0), duplicate (rc 3), unregistered stand-in (rc 5), missing jar
#    (rc 4), and the checker failures.
E="$T/e2e"; A="$T/aosp"
mkdir -p "$A/prebuilts/sdk/tools/linux/bin"
cat > "$A/prebuilts/sdk/tools/linux/bin/dexdump" <<'SH'
#!/bin/sh
# Replays <jar>.dump; <jar>.err goes to stderr and <jar>.rc is the exit code, if present.
[ "$1" = -f ] || { echo "stand-in dexdump: expected -f" >&2; exit 9; }
while IFS= read -r l; do printf '%s\n' "$l"; done < "$2.dump"
if [ -f "$2.err" ]; then while IFS= read -r l; do printf '%s\n' "$l" >&2; done < "$2.err"; fi
if [ -f "$2.rc" ]; then read rc < "$2.rc"; exit "$rc"; fi
exit 0
SH
chmod +x "$A/prebuilts/sdk/tools/linux/bin/dexdump"
setup() {  # setup <jar>...: fresh ADAPTER_ROOT, kBootClasspath = those jars in order, empty registry
    rm -rf "$E"
    mkdir -p "$E/src/framework/zygote-x/src" "$E/build/inner" "$E/out/aosp_fwk" "$E/out/app-bridge"
    { echo 'inline constexpr char kBootClasspath[] ='
      for j in "$@"; do echo "    \"/system/android/framework/$j:\""; done
      echo '    ;'; } > "$E/src/framework/zygote-x/src/oh_zygote_env.h"
    : > "$E/build/inner/aosp_native_modules.txt"
}
registry() { printf '%s\n' "$@" >> "$E/build/inner/aosp_native_modules.txt"; }
mkjar() {  # mkjar <jar> <spec>...: out/aosp_fwk/<jar>; spec "x/Y.class" = an entry, "dex:a/One,b/Two" = a classes*.dex
    python3 - "$E/out/aosp_fwk/$1" "${@:2}" <<'PY'
import sys, zipfile
p, dump, ndex = sys.argv[1], [], 0
with zipfile.ZipFile(p, "w") as z:
    for sp in sys.argv[2:]:
        if sp.startswith("dex:"):
            ndex += 1
            name = "classes.dex" if ndex == 1 else "classes%d.dex" % ndex
            z.writestr(name, b"x")
            cls = [c for c in sp[4:].split(",") if c]
            dump += ["Opened '%s:%s', DEX version '039'" % (p, name), "class_defs_size     : %d" % len(cls)]
            dump += ["  Class descriptor  : 'L%s;'" % c for c in cls]
        else:
            z.writestr(sp, b"x")
open(p + ".dump", "w").write("".join(l + "\n" for l in dump))
PY
}
run_xor() { env "$@" BUILD_INNER_INVOKED=1 ADAPTER_ROOT="$E" AOSP_ROOT="$A" bash "$SCRIPT" 2>&1; }
e2e() {  # e2e <label> <want-rc> <want-text> [!<text that must not appear>] [env...]
    local label=$1 want=$2 text=$3 not=""; shift 3
    case "${1:-}" in '!'*) not=${1#!}; shift ;; esac
    out=$(run_xor "$@"); rc=$?
    if [ "$rc" = "$want" ] && printf '%s\n' "$out" | grep -q -- "$text" \
       && { [ -z "$not" ] || ! printf '%s\n' "$out" | grep -q -- "$not"; }; then
        ok "e2e $label -> rc=$rc, '$text'${not:+, no '$not'}"
    else
        bad "e2e $label: rc=$rc (want $want), want '$text'${not:+, not '$not'}; output: $(printf '%s' "$out" | tail -4 | tr '\n' '|')"
    fi
}
STUBS=adapter-mainline-stubs.jar
# -- verdicts
setup j1.jar j2.jar; mkjar j1.jar dex:a/One; mkjar j2.jar dex:b/Two
e2e "clean"                           0 "no duplicate classes across  *2 BCP jars"
setup j1.jar j2.jar; mkjar j1.jar b/Two.class dex:a/One; mkjar j2.jar dex:b/Two
e2e "same class as entry and in dex"  1 "1 class(es) defined by BOTH \[1\] j1.jar and \[2\] j2.jar"
e2e "... counted, verdict duplicate"  1 "1 duplicate class(es) in total" "!no duplicate classes"
setup j1.jar j2.jar; mkjar j1.jar dex:a/One; mkjar j2.jar dex:a/One,b/Two
e2e "same class in dex of both jars"  1 "\[1\] j1.jar WINS (earlier on BCP)"
registry "keep-stub j1.jar j2.jar a.One   # reviewed"
e2e "... waived for that jar pair"    0 "ALLOWED 1 reviewed duplicate(s): \[1\] j1.jar shadows \[2\] j2.jar" "!FAIL"
setup j1.jar j2.jar; mkjar j1.jar dex:a/One; mkjar j2.jar dex:a/One
registry "keep-stub j2.jar j1.jar a.One"
e2e "a waiver for the other order does not apply" 1 "1 duplicate class(es) in total"
setup j1.jar $STUBS; mkjar j1.jar dex:a/One; mkjar $STUBS dex:s/Only
e2e "unregistered stand-in"           1 "1 unregistered stand-in class(es)"
e2e "... its verdict"                 1 "unregistered stand-in class(es) (see above)"
registry "stand-in s.Only"
e2e "registered stand-in"             0 "STAND-IN 1 stub class(es) .* (1 registered as known gaps)" "!FAIL"
setup j1.jar $STUBS j3.jar; mkjar j1.jar dex:a/One; mkjar $STUBS dex:s/Only
e2e "missing jar, named in the hint"  1 "BCP jar(s) missing: j3.jar"
e2e "... no stand-in verdict"         1 "stand-in check skipped" "!unregistered stand-in"
# Duplicate of a stub class: without its stub source the stubs jar is stale (do not
# delete); with the source the usual fix applies.
setup $STUBS j2.jar; mkjar $STUBS dex:p/Gone; mkjar j2.jar dex:p/Gone
e2e "stub duplicate, no stub source"  1 "1 of the 1 duplicate stub class(es) have no source" "!fix: remove the definition"
mkdir -p "$E/src/framework/aosp-stubs/mainline-stubs/java/p"; : > "$E/src/framework/aosp-stubs/mainline-stubs/java/p/Gone.java"
e2e "stub duplicate with its source"  1 "fix: remove the definition" "!have no source"
# -- checker failures, each fail-closed path on its own (PR #46 review F3)
clean() { setup j1.jar j2.jar; mkjar j1.jar dex:a/One; mkjar j2.jar dex:b/Two; }
clean; echo 3 > "$E/out/aosp_fwk/j2.jar.rc"; echo "W dexdump: bad dex" > "$E/out/aosp_fwk/j2.jar.err"
e2e "dexdump exits 3 after output"    1 "class extraction failed"
e2e "... and its stderr is shown"     1 "\[dexdump\] W dexdump: bad dex"
clean; : > "$E/out/aosp_fwk/j2.jar.dump"
e2e "dexdump prints nothing, exit 0"  1 "incomplete dexdump output"
clean; mkjar j2.jar dex:
e2e "a jar yields 0 classes"          1 "extracted 0 classes"
clean; printf 'not a zip' > "$E/out/aosp_fwk/j2.jar"
e2e "corrupt jar"                     1 "cannot list"
# dexdump printed both dex but the "Opened" line of the first is missing: its
# lines sit outside any dex (review X4).
clean; mkjar j2.jar dex:b/Two dex:c/Three
awk '!(/^Opened / && ++n == 1)' "$E/out/aosp_fwk/j2.jar.dump" > "$T/d" && cp "$T/d" "$E/out/aosp_fwk/j2.jar.dump"
e2e "first dex without its Opened line" 1 "1 of 2 dex opened, 0 dex not matching its header, 2 line(s) outside any dex"
# Per dex (PR #49 review F4): 2+2 announced, 1+3 printed -- the totals agree.
clean; mkjar j2.jar dex:b/Two,b/Two2 dex:c/One,c/Two
awk '/Class descriptor/ && $0 ~ /b\/Two2/ { held = $0; next } { print } END { }' "$E/out/aosp_fwk/j2.jar.dump" > "$T/d"
printf '%s\n' "  Class descriptor  : 'Lc/Three;'" >> "$T/d"; cp "$T/d" "$E/out/aosp_fwk/j2.jar.dump"
e2e "a dex short, the next one long"  1 "2 dex not matching its header"
# Output ends right after the second dex's "Opened" line (PR #49 R2 review): every
# count still agrees (2 of 2 opened, 1 descriptor for a header of 1, nothing outside a
# dex) -- only "one header per dex" sees the cut.
clean; mkjar j2.jar dex:b/Two dex:c/Three
awk '{ print } /^Opened / && ++n == 2 { exit }' "$E/out/aosp_fwk/j2.jar.dump" > "$T/d" && cp "$T/d" "$E/out/aosp_fwk/j2.jar.dump"
e2e "cut after the 2nd dex's Opened"  1 "2 of 2 dex opened, 1 dex not matching its header, 0 line(s) outside any dex"
# kBootClasspath read (PR #49 review F2) is covered by the injection below (sed, grep).

# 6. Fault injection (PR #46 review F1, PR #49 review F1/F2): the n-th call of one
#    tool fails, for every n, in three ways -- K: exit 2 at once; A: run, then exit
#    2; P: print only the first line, then exit 2 -- and with PATH holding every
#    command but that tool.  On the clean layout every run must end with rc != 0;
#    on the duplicate layout no failure may turn the duplicate into a pass.  Both
#    layouts have a jar with a .class entry and a dex, so a skipped dex is visible.
path_without() {  # path_without <tool>: a dir with links to every command on PATH but <tool>
    local d="$T/path-no-$1" p f b
    if [ ! -d "$d" ]; then
        mkdir "$d"
        local IFS=:
        for p in $PATH; do
            for f in "$p"/*; do
                b=${f##*/}
                [ "$b" = "$1" ] || [ -e "$d/$b" ] || [ ! -x "$f" ] || ln -s "$f" "$d/$b"
            done
        done
    fi
    echo "$d"
}
inject() {  # inject <tool> <site.slot|none> <K|A|P>, returns the private run directory
    local run real
    run=$(mktemp -d "$T/injection.XXXXXXXX") || return 1
    real=$(command -v "$1") || return 1
    cat > "$run/$1" <<SH || return 1
#!/bin/sh
site=call
# The first two sed stages run in the same pipe. Identify them by role,
# then number repeated class-entry calls (one per jar) within their site.
if [ "$1" = sed ]; then
    case "\${1:-}" in
        '-n') site=bcp-array ;;
        's|.*/||') site=bcp-path ;;
        's/\\.class\$//; s|/|.|g') site=class-entry ;;
        *) site=unexpected ;;
    esac
fi
i=1
while :; do
    slot="$run/\$site.\$i"
    /bin/mkdir "\$slot" 2>/dev/null && break
    [ -d "\$slot" ] || exit 125
    i=\$((i + 1))
done
[ "\$site.\$i" = "$2" ] || exec "$real" "\$@"
run_original() {
    "$real" "\$@"
    code=\$?
    printf '%s\\n' "\$code" > "\$slot/original.rc" || exit 125
    return "\$code"
}
# The wrapper waits for the fault subprocess and records its actual status.
# A marker written inside that subprocess cannot certify how it exited.
(
    case $3 in
        K) ;;
        A) run_original "\$@" ;;
        P) run_original "\$@" | { IFS= read -r l && printf '%s\\n' "\$l"; } > "\$slot/partial"
           /bin/cat "\$slot/partial" || exit 125 ;;
    esac
    printf '%s\\n' "$3" > "\$slot/injected" || exit 125
    exit 2
)
fault_rc=\$?
printf '%s\\n' "\$fault_rc" > "\$slot/fault.rc" || exit 125
exit "\$fault_rc"
SH
    chmod +x "$run/$1" || return 1
    printf '%s\n' "$run"
}
layout() {  # layout clean|dup
    setup j1.jar j2.jar
    mkjar j1.jar c/Three.class dex:a/One
    if [ "$1" = dup ]; then mkjar j2.jar dex:b/Two,a/One; else mkjar j2.jar dex:b/Two; fi
}
for lay in clean dup; do
    layout $lay
    for tool in python3 awk cat; do
        out=$(run_xor PATH="$(path_without "$tool")"); rc=$?
        [ "$rc" != 0 ] && ok "$lay: PATH without $tool -> rc=$rc" || bad "$lay: PATH without $tool -> rc 0"
    done
    for tool in awk cat sort comm grep sed tr mktemp; do
        tool_path=$(path_without "$tool")
        run=$(inject "$tool" none K) || { bad "$lay inject $tool: shim setup"; continue; }
        out=$(run_xor PATH="$run:$tool_path"); rc=$?
        slots=("$run"/*.*)
        base=0; verdict='no duplicate classes across'
        if [ "$lay" = dup ]; then base=1; verdict='BCP duplicate classes found'; fi
        if [ "$rc" != "$base" ] || [[ "$out" != *"$verdict"* ]] || [ ! -d "${slots[0]}" ]; then
            bad "$lay inject $tool: baseline rc=$rc (want $base), unexpected verdict or missing calls"
            continue
        fi
        # The clean and duplicate fixtures each have two BCP parser stages
        # and exactly one class-entry stage per jar.
        if [ "$tool" = sed ] && { [ "${#slots[@]}" != 4 ] || [ ! -d "$run/bcp-array.1" ] ||
            [ ! -d "$run/bcp-path.1" ] || [ ! -d "$run/class-entry.1" ] || [ ! -d "$run/class-entry.2" ]; }; then
            bad "$lay inject sed: baseline did not observe both BCP stages and both jar stages"
            continue
        fi
        for mode in K A P; do
            [ "$lay" = dup ] && [ "$mode" = A ] && continue   # A keeps all output: it cannot lose the duplicate
            missed=0
            for slot in "${slots[@]}"; do
                key=${slot##*/}
                run=$(inject "$tool" "$key" "$mode") || { bad "$lay inject $tool/$mode $key: shim setup"; missed=1; continue; }
                out=$(run_xor PATH="$run:$tool_path"); rc=$?
                injected=
                if [ -f "$run/$key/injected" ]; then
                    IFS= read -r injected < "$run/$key/injected" || injected=
                fi
                if [ "$injected" != "$mode" ]; then
                    bad "$lay inject $tool/$mode $key: fault not delivered (checker rc=$rc)"
                    missed=1
                    continue
                fi
                if ! cmp -s "$run/$key/fault.rc" <(printf '2\n'); then
                    bad "$lay inject $tool/$mode $key: fault subprocess did not exit 2"
                    missed=1
                    continue
                fi
                original_rc=missing
                if [ -f "$run/$key/original.rc" ] &&
                    IFS= read -r original_rc < "$run/$key/original.rc"; then
                    cmp -s "$run/$key/original.rc" <(printf '%s\n' "$original_rc") || original_rc=malformed
                elif [ -f "$run/$key/original.rc" ]; then
                    original_rc=malformed
                fi
                # grep's 1 means no match. P deliberately closes the pipe
                # after one line, so the writer can receive SIGPIPE.
                case "$mode:$tool:$original_rc" in
                    K:*:*|*:*:0|*:grep:1|P:*:141) ;;
                    *) bad "$lay inject $tool/$mode $key: original tool rc=$original_rc"
                       missed=1; continue ;;
                esac
                if [ "$mode" = P ] && { ! partial_lines=$(wc -l < "$run/$key/partial") ||
                    [ "$partial_lines" -gt 1 ]; }; then
                    bad "$lay inject $tool/$mode $key: partial output is missing or has more than one line"
                    missed=1
                    continue
                fi
                if [ "$tool/$mode/$key" = sed/P/bcp-path.1 ] &&
                    ! cmp -s "$run/$key/partial" <(printf 'j1.jar\n'); then
                    bad "$lay inject $tool/$mode $key: partial output differs from j1.jar first line"
                    missed=1
                    continue
                fi
                # A duplicate can already have been reported before a late
                # injected error. Require the checker's last output line.
                terminal=${out##*$'\n'}
                case "$rc:$terminal" in
                    0:*) bad "$lay inject $tool/$mode $key: checker rc=0 after verified injection"; missed=1 ;;
                    *'[bcp-dup][FAIL] checker error (rc='*|*'[bcp-dup][FAIL] cannot read the BCP order'*) ;;
                    *) bad "$lay inject $tool/$mode $key: no terminal tool-failure verdict after injection"
                       missed=1 ;;
                esac
            done
            [ "$missed" = 0 ] && ok "$lay inject $tool/$mode: each of its ${#slots[@]} calls failing -> rc!=0"
        done
    done
done

echo "RESULT $pass/$((pass+fail)) PASS"
[ $fail = 0 ] && [ $pass -gt 0 ]
