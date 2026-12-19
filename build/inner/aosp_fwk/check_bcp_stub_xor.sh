#!/bin/bash
# === GUARD: internal helper, do not invoke directly ===
if [ "${BUILD_INNER_INVOKED}" != "1" ]; then
    echo "[GUARD] $(basename "$0") is an internal helper — invoke via" >&2
    echo "        bash build/build_aosp_fwk.sh --target=bcp   (runs it automatically)" >&2
    echo "[GUARD] Escape hatch (debug only): BUILD_INNER_INVOKED=1 bash $(basename "$0")" >&2
    exit 2
fi
# === END GUARD ===
# ============================================================================
# check_bcp_stub_xor.sh — no class may be defined by two boot-classpath jars
# ============================================================================
#
# THE RULE.  Every class on the BCP must have exactly one definition.  When two
# jars define the same class, the one EARLIER in BOOTCLASSPATH order wins and
# the later definition is discarded — silently, with no error at build or run
# time.  dex2oat says so out loud while baking the boot image:
#
#   W compiler_driver.cc:1546] Skipping class android.nfc.NfcFrameworkInitializer
#     from framework.jar!classes2.dex previously found in adapter-mainline-stubs.jar
#
# ...but only after a full rebake, i.e. long after the mistake was made.  This
# script reaches the same verdict at build time, before anything is baked in.
#
# WHY IT MATTERS HERE.  src/framework/aosp-stubs/mainline-stubs/ holds no-op stubs for mainline
# classes (a legacy of the pre-migration era; CLAUDE.md's No-Stub discipline is
# retiring it module by module).  adapter-mainline-stubs.jar sits at BCP
# position 8 — BEFORE framework-connectivity{,-t}, framework-mediaprovider,
# framework.jar and oh-adapter-framework.  So a stub that outlives its module's
# migration does not merely linger: it OVERRIDES the real implementation, and
# the App silently gets methods that do nothing.
#
# Measured 2026-07-31: 27 stub classes shadowed the real Connectivity jars, and
# 6 stub classes still shadow framework.jar's own *FrameworkInitializer classes
# (which is how getSystemService() finds its service fetchers).
#
# ORDER DECIDES THE VERDICT, so this script reads the authoritative BCP order
# from kBootClasspath in src/framework/zygote-x/src/oh_zygote_env.h — the array
# the runtime actually uses (the zygote bootstrap and the B′ launcher both take it from there) — rather than guessing from a directory listing.
# (It read the retired appspawn-x main.cpp until 2026-08-11.  That file no longer
# participates in any build, so every BCP change had to remember to also touch a
# dead artifact or this check would silently validate a stale list.)
# (memory project_bcp_hardcoded_in_appspawnx: that array, gen_boot_image.sh's
# JARS and this check must stay in lockstep.)
#
# All jars here are d8 output -- the zip holds classes*.dex and (rarely) .class
# entries.  Class names come from prebuilts/sdk/tools/linux/bin/dexdump: a
# checked-in prebuilt, present after every repo sync and needing no build, so
# the check cannot skip because a host tool was never built.  If it is missing
# the check FAILS.  (Until 2026-11-10 an embedded python DEX parser did this;
# build scripts are .sh only.)  One accepted exception (PR #36 review F3,
# Copilot 2026-11-17): jar_class_names lists zip entry names with an inline
# `python3 -I -c` using the standard library only.  The build hosts need
# python3 to build AOSP anyway, the rule is about not adding .py build entry
# points, and the shell tools cannot give the stored name bytes (see there).
# Without python3 the listing fails and so does the check.
#
# Exit 0 = every class has exactly one definition and every stub class without a
# real implementation on the BCP is a registered [stand-in].  Exit 1 = duplicates,
# unregistered stand-ins, missing jars or a checker error.
# ============================================================================
set -o pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# Three levels up, not two: this script lives in build/inner/aosp_fwk/, so
# ../.. lands on build/ and every ADAPTER_ROOT-derived path gained a spurious
# build/ segment.  The effect was silent — the first such path is MAIN_CPP, so
# the script exited "cannot read BCP order" on every run and the duplicate-class
# check it exists to perform never actually ran.
ADAPTER_ROOT="${ADAPTER_ROOT:-$(cd "$SCRIPT_DIR/../../.." && pwd)}"
# ---- F-3 guard: oh-adapter-framework.jar has exactly one home -------------
# compile_oh_adapter_framework.sh:36-39 fixes out/app-bridge/ as the sole
# output for this jar and forbids copying it to out/aosp_fwk/.  That rule was
# introduced after a copy already existed in out/aosp_fwk/, and the leftover
# sat there for months: on 2026-08-07 it was pulled and deployed as if it were
# a fresh build (it was four months old and missing AppSchedulerBridge /
# PackageManagerAdapter), which made RegisterNatives fail across the board and
# froze the app before bindApplication.  A build returning OK says nothing
# about which file the operator then picks up, so the rule is enforced here
# rather than left as a comment.
STRAY_JAR="$ADAPTER_ROOT/out/aosp_fwk/oh-adapter-framework.jar"
if [ -e "$STRAY_JAR" ]; then
    echo "[bcp-dup][FAIL] $STRAY_JAR exists — oh-adapter-framework.jar must live" >&2
    echo "                only in out/app-bridge/ (compile_oh_adapter_framework.sh F-3)." >&2
    echo "                Delete the stray copy; deploying it ships a stale jar." >&2
    exit 1
fi

MAIN_CPP="$ADAPTER_ROOT/src/framework/zygote-x/src/oh_zygote_env.h"
SEARCH_DIRS="$ADAPTER_ROOT/out/aosp_fwk $ADAPTER_ROOT/out/app-bridge"


log()  { echo "[bcp-dup] $*"; }
fail() { echo "[bcp-dup][FAIL] $*" >&2; }

# ---- 1. authoritative BCP order ------------------------------------------
if [ ! -f "$MAIN_CPP" ]; then
    fail "cannot read BCP order: $MAIN_CPP missing"
    exit 1
fi
# Every stage's status is checked (PR #49 review F2): a stage that printed part of
# the list and then failed must not pass as a shorter BCP.  grep's 1 (no match)
# falls through to the "parsed 0 jars" message below.
BCP_ORDER=$(sed -n '/char kBootClasspath\[\] =/,/;/p' "$MAIN_CPP" \
            | grep -oE '"/system/android/framework/[A-Za-z0-9._-]+\.jar' \
            | sed 's|.*/||'
            st="${PIPESTATUS[*]}"
            [ "$st" = "0 0 0" ] || [ "$st" = "0 1 0" ] || { echo "status $st" >&2; exit 1; }) || {
    fail "cannot read the BCP order from kBootClasspath in $MAIN_CPP (see the status above)"
    exit 1
}
if [ -z "$BCP_ORDER" ]; then
    # Silence here would look identical to "no duplicates".  Fail loudly.
    fail "parsed 0 jars from kBootClasspath — the array's shape changed; fix this parser"
    exit 1
fi
N_JARS=$(printf '%s\n' "$BCP_ORDER" | wc -l)
log "BCP order from main.cpp: $N_JARS jars"

# ---- 2+3. extract class sets and compare ---------------------------------
# Duplicate detection is an awk associative array keyed by class name -- no
# sorting is involved in deciding WHETHER two jars share a class.  The first
# version of this script intersected sorted lists with `comm`, and it reported
# a FALSE PASS: the lists were sorted by code point while comm followed the
# locale's collation, so comm rejected every input and produced empty
# intersections while still exiting 0.  Every sort below is LC_ALL=C and is
# only used to order the report.
# Return codes: 0 clean, 3 duplicate classes, 4 BCP jar(s) missing, anything
# else = the checker itself failed (waiver registry, extractor ...).
# Class names of one jar: .class entries plus the dex class descriptors, one
# per line (unsorted, may repeat).  LC_ALL=C for every stage (PR #35 review
# R5): under a UTF-8 locale BSD grep silently drops a line holding bytes that
# are not valid UTF-8 and BSD sed / tr stop with "illegal byte sequence", so a
# jar was under-counted while the check still passed.  GNU tools do not fail
# this way, which is why the Linux build hosts never showed it.  Entry names
# and dex descriptors are handled as raw bytes, so a name that is not valid
# UTF-8 is kept exactly; tool/tests/host_bcp_xor_locale_test.sh pins this with
# a non-UTF-8 entry name and descriptor.
# No step may fail silently (PR #46 review F1): an intermediate result that could
# not be produced or read is a failure, never "nothing found".  A step that
# fails, is killed or is missing from PATH fails the check.
all_zero() {  # all_zero "<PIPESTATUS[*]>": every stage exited 0
    local s
    for s in $1; do [ "$s" = 0 ] || return 1; done
}
is_count() { case "$1" in ''|*[!0-9]*) return 1 ;; esac; }
nlines() {  # nlines <file>: its non-empty line count, only if grep worked
    local n
    n=$(grep -c . "$1")
    [ $? -le 1 ] && is_count "$n" && echo "$n"
}
broke() {  # broke <step> <status>: report a failed step and drop the work dir
    echo "[bcp-dup][FAIL] $1 failed (status $2) -- refusing to report PASS" >&2
    rm -rf "$work"
}

jar_class_names() {  # jar_class_names <jar> <dexdump>
    local LC_ALL=C; export LC_ALL
    local entries ndex st err
    # Entry names come from Python's zipfile, re-encoded to the exact bytes stored
    # in the archive (UTF-8 when the entry's UTF-8 flag is set, else CP437, which
    # maps all 256 byte values), so the .class path and the dexdump path yield the
    # same bytes for the same class.  Not unzip -Z1 (PR #36 review N1): macOS unzip
    # prints every byte >= 0x80 as '?' in the C locale and still turns some valid
    # UTF-8 into '?' in a UTF-8 locale (the last byte of U+4E2D), so a class seen
    # as an entry in one jar and in dex in another no longer matched.  Info-ZIP on
    # the Linux build hosts prints raw bytes in C, C.UTF-8 and en_US.UTF-8 alike
    # (UnZip 6.00 Debian, measured 2026-11-17); zipfile removes the question.
    # orig_filename, not filename (PR #36 review F5): filename is cut at the first
    # NUL and newer Pythons may replace it from the Info-ZIP Unicode Path extra
    # field; orig_filename is the name as stored.
    # Known limitation (PR #36 review F2, on main before this change): a class name
    # with a character >= U+10000 differs between the two paths -- dex strings are
    # MUTF-8 (a surrogate pair, 6 bytes) and zip names are UTF-8 (4 bytes), so such
    # a class seen as an entry in one jar and in dex in another would not match.
    # The tracked BCP jars have no .class entries and no non-ASCII names (2026-11-17).
    entries=$(python3 -I -c '
import sys, zipfile
with zipfile.ZipFile(sys.argv[1]) as z:
    for i in z.infolist():
        sys.stdout.buffer.write(i.orig_filename.encode("utf-8" if i.flag_bits & 0x800 else "cp437") + b"\n")
' "$1") || { echo "[bcp-dup][FAIL] cannot list $1" >&2; return 1; }
    # .class entries.  grep exits 1 when there are none (the normal case); 2 is an
    # error (PR #46 review F5).
    printf '%s\n' "$entries" | grep '\.class$' | sed 's/\.class$//; s|/|.|g'
    st="${PIPESTATUS[*]}"
    case "$st" in
        "0 0 0"|"0 1 0") ;;
        *) echo "[bcp-dup][FAIL] cannot read the .class entries of $1 (status $st)" >&2; return 1 ;;
    esac
    # grep -c, not grep -q: under pipefail an early-exiting grep -q makes the
    # writer die of SIGPIPE on a long listing and the test false.
    ndex=$(printf '%s\n' "$entries" | grep -Ec '^classes[0-9]*\.dex$')
    [ $? -le 1 ] && is_count "$ndex" || { echo "[bcp-dup][FAIL] cannot count the dex entries of $1" >&2; return 1; }
    [ "$ndex" -gt 0 ] || return 0
    # dexdump -f also prints each dex's header.  The descriptors are reconciled with
    # it (PR #46 review F2, PR #49 review F4), so output cut short with exit 0 still
    # fails: one "Opened '...'" line per classes*.dex entry; within each dex exactly
    # one class_defs_size header and as many descriptors as it says; no header or
    # descriptor before the first "Opened" line.  Format checked on the prebuilt dexdump
    # (measured: framework.jar 5 dex, 36608 = 36608).  Every
    # stage's status comes from PIPESTATUS, not the caller's pipefail (PR #36 review
    # F1).  dexdump's stderr is kept and shown on failure (PR #46 review F6).
    err=$(mktemp) || return 1
    "$2" -f "$1" 2>"$err" \
        | awk -v want_dex="$ndex" -v jar="$1" -v Q="'" '
            function close_dex() { if (nopen && (dgot != dwant || dhdr != 1)) nbad++ }
            /^Opened / { close_dex(); nopen++; dgot = 0; dwant = 0; dhdr = 0 }
            /^class_defs_size *: *[0-9]+ *$/ {
                if (!nopen) { nstray++; next }
                v = $0; sub(/^class_defs_size *: */, "", v); dwant += v; dhdr++ }
            $0 ~ ("^ *Class descriptor *: " Q "L.*;" Q "$") {
                c = $0; sub("^ *Class descriptor *: " Q "L", "", c); sub(";" Q "$", "", c); print c
                if (nopen) dgot++; else nstray++ }
            END {
                close_dex()
                if (nopen != want_dex || nbad || nstray) {
                    printf "[bcp-dup][FAIL] incomplete dexdump output for %s: %d of %d dex opened, %d dex not matching its header, %d line(s) outside any dex\n", jar, nopen, want_dex, nbad, nstray > "/dev/stderr"
                    exit 3
                }
            }' \
        | tr '/' '.'
    st="${PIPESTATUS[*]}"
    if [ "$st" != "0 0 0" ]; then
        echo "[bcp-dup][FAIL] dexdump failed on $1 (pipeline status $st)" >&2
        sed 's/^/[dexdump] /' "$err" | head -20 >&2
        rm -f "$err"
        return 1
    fi
    rm -f "$err"
}

xor_check() {
    local aosp dexdump registry work i j d path n missing viol st bad c f standin_new
    # The whole check runs in the C locale (R5): registry awk, class
    # extraction, sort and comm all see bytes, never the caller's locale.
    local LC_ALL=C; export LC_ALL
    aosp="${AOSP_ROOT:-$HOME/aosp}"
    dexdump="$aosp/prebuilts/sdk/tools/linux/bin/dexdump"
    if [ ! -x "$dexdump" ]; then
        echo "[bcp-dup][FAIL] dexdump not found at $dexdump -- cannot extract classes" >&2
        return 1
    fi
    # The waiver list lives in inner/aosp_native_modules.txt's [keep-stub]
    # section, next to the rationale for each waiver -- not duplicated here.
    # Each waiver is a deliberate, reviewed duplicate (the *FrameworkInitializer
    # stubs that must shadow framework.jar's real ones, 2026-07-31 decision);
    # anything NOT listed there still fails the build.
    registry="$ADAPTER_ROOT/build/inner/aosp_native_modules.txt"
    if [ ! -r "$registry" ]; then
        # No silent fallback to "no waivers": that would turn a reviewed
        # exception into a build failure and send someone hunting a phantom.
        echo "[bcp-dup][FAIL] cannot read waiver registry $registry" >&2
        return 1
    fi
    work=$(mktemp -d) || return 1
    awk '{ sub(/#.*/, "") } $1 == "keep-stub" {
            if (NF != 4) { print "BAD\t" $0; next }
            print $2 "\t" $3 "\t" $4 }' "$registry" | LC_ALL=C sort -u > "$work/waivers"
    st="${PIPESTATUS[*]}"; all_zero "$st" || { broke "reading keep-stub lines" "$st"; return 1; }
    bad=$(grep '^BAD' "$work/waivers"); [ $? -le 1 ] || { broke "scanning keep-stub lines" grep; return 1; }
    if [ -n "$bad" ]; then
        echo "[bcp-dup][FAIL] malformed keep-stub line in $registry: $(printf '%s\n' "$bad" | head -1 | cut -f2-)" >&2
        rm -rf "$work"; return 1
    fi
    n=$(nlines "$work/waivers") || { broke "counting waivers" grep; return 1; }
    echo "[bcp-dup] reviewed waivers loaded from registry: $n"
    # [stand-in] (2026-11-17, fix/stubs-ext): stub classes that have NO real
    # definition anywhere on the BCP.  An app calling one gets an empty class
    # and NoSuchMethodError -- the way the ext stand-ins (tagsoup, libphonenumber,
    # rappor) hid a missing boot jar until Patreon's Html.fromHtml crashed.  Each
    # must be a reviewed, registered known gap; see the registry section.
    awk '{ sub(/#.*/, "") } $1 == "stand-in" {
            if (NF != 2) { print "BAD\t" $0; next }
            print $2 }' "$registry" | LC_ALL=C sort -u > "$work/standins"
    st="${PIPESTATUS[*]}"; all_zero "$st" || { broke "reading stand-in lines" "$st"; return 1; }
    bad=$(grep '^BAD' "$work/standins"); [ $? -le 1 ] || { broke "scanning stand-in lines" grep; return 1; }
    if [ -n "$bad" ]; then
        echo "[bcp-dup][FAIL] malformed stand-in line in $registry: $(printf '%s\n' "$bad" | head -1 | cut -f2-)" >&2
        rm -rf "$work"; return 1
    fi
    n=$(nlines "$work/standins") || { broke "counting stand-ins" grep; return 1; }
    echo "[bcp-dup] reviewed stand-ins loaded from registry: $n"

    i=0; missing=""
    : > "$work/all"
    for j in $BCP_ORDER; do
        i=$((i + 1)); path=""
        for d in $SEARCH_DIRS; do
            if [ -f "$d/$j" ]; then path="$d/$j"; break; fi
        done
        if [ -z "$path" ]; then
            # A BCP jar that is not there cannot be checked, and the boot image /
            # device BCP needs it anyway (2026-11-09 build-script audit, R-067).
            echo "[bcp-dup][FAIL]   [$i] $j — not found in out/aosp_fwk or out/app-bridge" >&2
            missing="$missing $j"
            continue
        fi
        # A failed extractor fails the check; a partial list must not pass as a
        # short one (PR #36 review N2).  Both statuses come from PIPESTATUS, so this
        # does not rest on the pipefail above (review F1).
        jar_class_names "$path" "$dexdump" | LC_ALL=C sort -u > "$work/c.$i"
        st="${PIPESTATUS[*]}"
        if [ "$st" != "0 0" ]; then
            echo "[bcp-dup][FAIL]   [$i] $j — class extraction failed; refusing to report PASS" >&2
            rm -rf "$work"; return 1
        fi
        n=$(nlines "$work/c.$i") || { broke "counting the classes of $j" grep; return 1; }
        if [ "$n" = "0" ]; then
            echo "[bcp-dup][FAIL]   [$i] $j — extracted 0 classes; extractor broken, refusing to report PASS" >&2
            rm -rf "$work"; return 1
        fi
        echo "[bcp-dup]   [$i] $j — $n classes"
        awk -v i="$i" -v j="$j" '{ print i "\t" j "\t" $0 }' "$work/c.$i" >> "$work/all" \
            || { broke "collecting the classes of $j" "$?"; return 1; }
    done

    # Every (earlier, later) jar pair that defines the same class, marked
    # W (reviewed waiver for exactly that jar pair + class) or R (violation).
    awk -F'\t' -v WF="$work/waivers" '
        BEGIN { while ((getline l < WF) > 0) W[l] = 1 }
        { if ($3 in own) own[$3] = own[$3] "\034" $1 "\t" $2; else own[$3] = $1 "\t" $2 }
        END {
            for (c in own) {
                n = split(own[c], o, "\034")
                for (x = 1; x <= n; x++) for (y = x + 1; y <= n; y++) {
                    split(o[x], a, "\t"); split(o[y], b, "\t")
                    w = ((a[2] "\t" b[2] "\t" c) in W) ? "W" : "R"
                    print a[1] "\t" b[1] "\t" a[2] "\t" b[2] "\t" w "\t" c
                }
            }
        }' "$work/all" | LC_ALL=C sort -t "$(printf '\t')" -k1,1n -k2,2n -k6,6 > "$work/pairs"
    st="${PIPESTATUS[*]}"; all_zero "$st" || { broke "pairing classes across jars" "$st"; return 1; }

    # Report per jar pair: waived ones are shown every build (never hidden),
    # real ones fail with the winner named.
    awk -F'\t' -v VF="$work/viol" '
        function flush(   k) {
            if (key == "") return
            if (nw > 0) {
                print "[bcp-dup] ALLOWED " nw " reviewed duplicate(s): [" ai "] " an " shadows [" bi "] " bn
                for (k = 1; k <= nw; k++) print "[bcp-dup]     ~ " wl[k]
            }
            if (nr > 0) {
                viol += nr
                print "[bcp-dup][FAIL] " nr " class(es) defined by BOTH [" ai "] " an " and [" bi "] " bn > "/dev/stderr"
                print "[bcp-dup][FAIL]     -> [" ai "] " an " WINS (earlier on BCP); the copy in " bn " is DISCARDED" > "/dev/stderr"
                for (k = 1; k <= nr && k <= 12; k++) print "          " rl[k] > "/dev/stderr"
                if (nr > 12) print "          ... and " (nr - 12) " more" > "/dev/stderr"
            }
            nw = 0; nr = 0
        }
        { k2 = $1 "\t" $2
          if (k2 != key) { flush(); key = k2; ai = $1; bi = $2; an = $3; bn = $4 }
          if ($5 == "W") wl[++nw] = $6; else rl[++nr] = $6 }
        END { flush(); print viol + 0 > VF }' "$work/pairs" \
        || { broke "reporting duplicates" "$?"; return 1; }
    # The count must be read back as a number; no default (PR #46 review F1).
    viol=$(cat "$work/viol") && is_count "$viol" \
        || { broke "reading the duplicate count" "'${viol}'"; return 1; }

    # Duplicates of a stub class whose stub source is gone mean the stubs jar is
    # older than src/ (e.g. a tracked out/ tree from before #31), not that a stub
    # must be deleted (PR #46 review F4).  Only feeds the hint at the end.
    # Counted per class (PR #49 review F6); the heuristic relies on one top-level
    # class per .java file and a single source root (compile_apex_stubs.sh).
    STALE_STUBS=0; STUB_DUPS=0; DUP_CLASSES=0
    awk -F'\t' '$5 == "R" { print $6 }' "$work/pairs" | LC_ALL=C sort -u > "$work/dupcls"
    st="${PIPESTATUS[*]}"; all_zero "$st" || { broke "listing duplicate classes" "$st"; return 1; }
    awk -F'\t' '$5 == "R" && ($3 == "adapter-mainline-stubs.jar" || $4 == "adapter-mainline-stubs.jar") { print $6 }' \
        "$work/pairs" | LC_ALL=C sort -u > "$work/stubdup"
    st="${PIPESTATUS[*]}"; all_zero "$st" || { broke "listing stub duplicates" "$st"; return 1; }
    DUP_CLASSES=$(nlines "$work/dupcls") && STUB_DUPS=$(nlines "$work/stubdup") \
        || { broke "counting duplicate classes" grep; return 1; }
    while IFS= read -r c; do
        c=${c%%\$*}
        [ -f "$ADAPTER_ROOT/src/framework/aosp-stubs/mainline-stubs/java/${c//.//}.java" ] || STALE_STUBS=$((STALE_STUBS + 1))
    done < "$work/stubdup"

    # Stand-ins: classes whose ONLY definition on the BCP is the stubs jar.
    if [ -n "$missing" ]; then
        # The classes of a missing jar would all look like stand-ins (PR #46 review F4).
        echo "[bcp-dup][WARN] stand-in check skipped: BCP jar(s) missing (see below)"
        standin_new=0
    else
        awk -F'\t' '{ n[$3]++; if ($2 == "adapter-mainline-stubs.jar") s[$3] = 1 }
            END { for (c in s) if (n[c] == 1) print c }' "$work/all" | LC_ALL=C sort -u > "$work/stubonly"
        st="${PIPESTATUS[*]}"; all_zero "$st" || { broke "listing stub-only classes" "$st"; return 1; }
        LC_ALL=C comm -23 "$work/stubonly" "$work/standins" > "$work/standin-new" \
            || { broke "comparing stand-ins" "$?"; return 1; }
        LC_ALL=C comm -13 "$work/stubonly" "$work/standins" > "$work/standin-stale" \
            || { broke "comparing stand-ins" "$?"; return 1; }
        n=$(nlines "$work/stubonly") && c=$(nlines "$work/standins") && standin_new=$(nlines "$work/standin-new") \
            && f=$(nlines "$work/standin-stale") || { broke "counting stand-ins" grep; return 1; }
        echo "[bcp-dup] STAND-IN $n stub class(es) with no real implementation on the BCP ($c registered as known gaps)"
        if [ "$standin_new" != "0" ]; then
            echo "[bcp-dup][FAIL] $standin_new unregistered stand-in class(es): an empty stub would silently replace a" \
                 "missing real library -- bring the real module onto the BCP, or register a reviewed 'stand-in' line:" >&2
            head -12 "$work/standin-new" | sed 's/^/          /' >&2
        fi
        if [ "$f" != "0" ]; then
            echo "[bcp-dup][WARN] $f registered stand-in(s) are no longer stand-ins; delete their lines:"
            head -12 "$work/standin-stale" | sed 's/^/          /'
        fi
    fi
    rm -rf "$work"

    if [ -n "$missing" ]; then
        echo "[bcp-dup][FAIL] $(echo $missing | wc -w) BCP jar(s) missing, refusing to report PASS:$missing" >&2
        MISSING_JARS=$missing
        return 4
    fi
    if [ "$viol" != "0" ]; then
        echo "[bcp-dup][FAIL] $viol duplicate class(es) in total" >&2
        return 3
    fi
    [ "$standin_new" = "0" ] || return 5
    return 0
}
xor_check
RC=$?

# exit codes: 0 clean, 3 duplicate classes, 4 BCP jar(s) missing,
# 5 unregistered stand-in class(es) (and no duplicates),
# anything else = the checker itself failed (waiver registry, extractor ...).
if [ "$RC" -eq 4 ]; then
    # A tracked out/ tree is not a build: ext.jar, for one, is not tracked, and the
    # tracked stubs jar can be older than the sources (round 3, 2026-11-17: run this
    # after plan step B2, not on the tracked tree).
    fail "BCP jar(s) missing:$MISSING_JARS — build them before running this guard"
    fail "     (BCP jars: build_aosp_fwk.sh, compile_apex_stubs.sh; oh-adapter-framework.jar:"
    fail "     build_adapter.sh.  A tracked out/ tree is not a build.)"
    exit 1
elif [ "$RC" -eq 5 ]; then
    fail "unregistered stand-in class(es) (see above): a stub with no real implementation on the BCP"
    fail "fix: build the real module onto the BCP and delete the stub, or add a reviewed"
    fail "     'stand-in <class>' line to build/inner/aosp_native_modules.txt [stand-in]."
    exit 1
elif [ "$RC" -ne 0 ] && [ "$RC" -ne 3 ]; then
    fail "checker error (rc=$RC, see above)"
    exit 1
fi
if [ "$RC" -eq 3 ]; then
    fail "BCP duplicate classes found (count above)"
    if [ "${STALE_STUBS:-0}" != "0" ]; then
        fail "$STALE_STUBS of the $STUB_DUPS duplicate stub class(es) have no source in src/framework/aosp-stubs/mainline-stubs/java/:"
        fail "     adapter-mainline-stubs.jar is older than the sources.  Rebuild it (build_aosp_fwk.sh,"
        fail "     compile_apex_stubs.sh) and run this again; for those classes, do not delete anything."
    fi
    if [ "${STALE_STUBS:-0}" != "${DUP_CLASSES:-}" ]; then
        [ "${STALE_STUBS:-0}" = "0" ] || fail "for the other duplicate classes:"
        fail "fix: remove the definition from whichever jar should NOT own the class."
        fail "     For adapter-mainline-stubs.jar that means deleting the stub .java from"
        fail "     src/framework/aosp-stubs/mainline-stubs/java/ (verify first that the winning jar covers"
        fail "     every member the stub declared — signature level, not just names)."
    fi
    exit 1
fi

log "no duplicate classes across $N_JARS BCP jars"
exit 0
