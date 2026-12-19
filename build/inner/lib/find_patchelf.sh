#!/bin/bash
# find_patchelf.sh — one patchelf lookup for every post-link PT_INTERP rewrite (T177).
#
# Sourced by build_debuggerd.sh, inner/compile_dex2oat_device.sh and inner/zygote-x/compile_zygote_x.sh, which
# used to carry three copies of a loop that tried only ~/.local/bin, PATH and /usr/bin.  On a node that keeps
# the tool in a custom tool directory or PATH, every one of them stopped with "patchelf not found".  The callers look it up
# BEFORE building, not after copying their binaries into out/.
#
# find_patchelf sets PATCHELF to the first candidate that is a patchelf, in this order:
#   1. $PATCHELF, when the caller exported one (an explicit choice that is not a patchelf fails the lookup; it is
#      never silently replaced by another candidate);
#   2. ~/.local/bin/patchelf             (pip3 install --user patchelf, the documented install);
#   3. patchelf on PATH;
#   4. /usr/bin/patchelf.
# "Is a patchelf": a name without a slash is resolved on PATH only (type -P: never a shell builtin or function);
# the result must be a regular, executable file whose --version line starts with "patchelf" (a directory passes
# -x, and PATCHELF=printf used to "work").  PATCHELF is set to an ABSOLUTE path: the callers cd into the AOSP
# tree before they run it, so a relative override or a relative PATH entry would no longer resolve.
# It prints the choice and its version (receipts can tell which patchelf rewrote a binary) and returns 0; with
# none found it prints every location it tried and returns 1.

# _patchelf_resolve CANDIDATE: print the patchelf file it names, or fail.
_patchelf_resolve() {
    local p d
    case "$1" in
        */*) p="$1" ;;
        *)   p=$(type -P "$1") || return 1 ;;
    esac
    [ -f "$p" ] && [ -x "$p" ] || return 1
    "$p" --version 2>/dev/null | head -1 | grep -q '^patchelf' || return 1
    d="${p%/*}"; [ -n "$d" ] || d=/        # p always has a slash here: type -P returns a path
    # CDPATH= : with CDPATH set, a relative cd may land elsewhere and print that path (Codex r3)
    d=$(CDPATH= cd -- "$d" && pwd -P) || return 1
    p="$d/${p##*/}"
    case "$p" in /*) ;; *) return 1 ;; esac
    [ -f "$p" ] && [ -x "$p" ] || return 1
    echo "$p"
}

find_patchelf() {
    local c p tried=() shared=()
    if [ -n "${PATCHELF:-}" ]; then
        if p=$(_patchelf_resolve "$PATCHELF"); then
            PATCHELF="$p"
            echo "  patchelf: $PATCHELF ($("$PATCHELF" --version 2>/dev/null | head -1)) [from \$PATCHELF]"
            return 0
        fi
        echo "  FAIL: \$PATCHELF=$PATCHELF is not a patchelf (a regular executable file answering --version)" >&2
        return 1
    fi
    for c in "$HOME/.local/bin/patchelf" patchelf /usr/bin/patchelf; do
        tried+=("$c")
        if p=$(_patchelf_resolve "$c"); then
            PATCHELF="$p"
            echo "  patchelf: $PATCHELF ($("$PATCHELF" --version 2>/dev/null | head -1))"
            return 0
        fi
    done
    PATCHELF=""
    echo "  FAIL: patchelf not found. Tried: ${tried[*]}" >&2
    echo "        Install it (pip3 install --user patchelf or apt install patchelf) or export PATCHELF=<path>." >&2
    return 1
}
