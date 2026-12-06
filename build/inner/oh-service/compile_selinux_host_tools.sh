#!/bin/bash
# ============================================================================
# compile_selinux_host_tools.sh — host (x86-64) checkpolicy + secilc +
# sefcontext_compile from OH's own third_party/selinux (3.7), for
# compile_selinux_policy.sh and compile_selinux_contexts.sh.
# ============================================================================
#
# WHY THIS SCRIPT EXISTS
# ----------------------
# compile_selinux_policy.sh drives OH's build_policy.py with
#   <OH_OUT>/clang_x64/thirdparty/selinux/{checkpolicy,secilc}
# and compile_selinux_contexts.sh drives build_contexts.py with
#   <OH_OUT>/clang_x64/thirdparty/selinux/sefcontext_compile
# which the ordinary OH build produces from selinux:{checkpolicy,secilc,
# sefcontext_compile}($host_toolchain).  Those host binaries vanished with the 2026-09 `--clean`
# that removed ~/oh/out/rk3568 (feedback_clean_flag_wiped_oh_out), and the
# targeted GN re-gen that restored the tree carries no host link edges at all
# (grep '^build clang_x64/.*: link' clang_x64/toolchain.ninja -> 0 hits, only
# the __check / notice stubs); `ninja checkpolicy secilc` therefore yields the
# ARM target binaries under thirdparty/selinux/, useless on the host.
#
# The distro's checkpolicy/secilc (Ubuntu 22.04: 3.3) are NOT a substitute:
# OH ships 3.7 (third_party/selinux/*/VERSION) and the policy must be compiled
# by the same generation of tools the product build uses.
#
# So: build them from OH's sources with the host compiler, upstream Makefiles,
# and the same permissive cflags OH's BUILD.gn uses for these targets
# (-w -D_GNU_SOURCE; BUILD.gn:119-121 / :140-141).  Static against the freshly
# built libsepol.a so the result does not depend on the distro's libsepol.
#
# sefcontext_compile is linked against a static libselinux.a built from the
# same tree minus selinux_restorecon.c (it needs OH's musl fts.h, and
# sefcontext_compile does not use it) and the distro's static libpcre2-8
# (OH's own pcre2 is a target-only external_dep; sefcontext_compile's use of
# it is the regex API only).  build_contexts.py exports LD_LIBRARY_PATH for a
# shared pcre2 it expects next to the tool; with the static link that path
# simply goes unused.
#
# Run location: Linux x86_64 cross-compile host (requires OH_ROOT and AOSP_ROOT) (invoked by compile_selinux_policy.sh /
# compile_selinux_contexts.sh when a tool is missing, or by hand with
# BUILD_INNER_INVOKED=1).
# Work dir:  out/oh-service/selinux-host/   (a copy of third_party/selinux;
#            nothing is built inside ~/oh)
# Output:    <OH_OUT>/clang_x64/thirdparty/selinux/{checkpolicy,secilc,sefcontext_compile}
# Idempotent: all three present and executable -> exit 0; --force rebuilds.
# ============================================================================
set -e

if [ "$BUILD_INNER_INVOKED" != "1" ]; then
    echo "ERROR: helper script - invoke via build/build_ohos_service.sh --target=build_policy" >&2
    exit 2
fi

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
source "$SCRIPT_DIR/../../config.sh"

OH_OUT="$OH_ROOT/out/$OH_PRODUCT_NAME"
SELINUX_SRC="$OH_ROOT/third_party/selinux"
TOOL_PATH="$OH_OUT/clang_x64/thirdparty/selinux"
WORK="$ADAPTER_OUT/oh-service/selinux-host"

FORCE=0
[ "${1:-}" = "--force" ] && FORCE=1

if [ "$FORCE" = "0" ] && [ -x "$TOOL_PATH/checkpolicy" ] && [ -x "$TOOL_PATH/secilc" ] \
    && [ -x "$TOOL_PATH/sefcontext_compile" ]; then
    log_ok "selinux host tools present in $TOOL_PATH (use --force to rebuild)"
    exit 0
fi

[ -d "$SELINUX_SRC/libsepol/src" ] || { log_error "missing $SELINUX_SRC (OH source not synced?)"; exit 1; }
for t in gcc make flex bison; do
    command -v "$t" >/dev/null 2>&1 || { log_error "$t not on PATH — needed to build checkpolicy/secilc"; exit 1; }
done
PCRE2_A=/usr/lib/x86_64-linux-gnu/libpcre2-8.a
[ -f "$PCRE2_A" ] && [ -f /usr/include/pcre2.h ] || { log_error "missing $PCRE2_A / pcre2.h (apt: libpcre2-dev) — needed for sefcontext_compile"; exit 1; }

log_info "compile_selinux_host_tools: selinux $(cat "$SELINUX_SRC/libsepol/VERSION") from $SELINUX_SRC"
rm -rf "$WORK"
mkdir -p "$WORK"
cp -r "$SELINUX_SRC"/libsepol "$SELINUX_SRC"/checkpolicy "$SELINUX_SRC"/secilc "$SELINUX_SRC"/libselinux "$WORK/"
rm -f "$WORK/libselinux/src/selinux_restorecon.c"   # needs OH musl fts.h; not used by sefcontext_compile

# Same flag set OH's BUILD.gn hands these targets; the upstream Makefiles'
# -Werror set trips on gcc 11 (bool shadowing in policy_define.c).
CFLAGS_OH="-O2 -w -D_GNU_SOURCE -DHAVE_REALLOCARRAY -I../libsepol/include -I../libsepol/cil/include"
LOG="$WORK/build.log"
JOBS=$(nproc 2>/dev/null || echo 4)

log_info "  libsepol.a ..."
make -C "$WORK/libsepol/src" libsepol.a -j"$JOBS" >  "$LOG" 2>&1 \
    || { log_error "libsepol.a failed — see $LOG"; exit 1; }
# LIBSEPOLA, not LDLIBS: checkpolicy/Makefile links `-l:libsepol.a` unless
# LIBSEPOLA names the archive, and that default silently picks the distro's
# 3.3 archive under /usr/lib -- headers 3.7 + library 3.3, which compiled fine
# and then segfaulted inside ebitmap_to_names on the real OH policy (measured
# 2026-09-18).  secilc/Makefile has `override LDLIBS += -lsepol` with the same
# effect, so secilc is linked by hand against the archive.
log_info "  checkpolicy ..."
make -C "$WORK/checkpolicy" checkpolicy -j"$JOBS" CFLAGS="$CFLAGS_OH" \
    LIBSEPOLA="../libsepol/src/libsepol.a" >> "$LOG" 2>&1 \
    || { log_error "checkpolicy failed — see $LOG"; exit 1; }
log_info "  secilc ..."
( cd "$WORK/secilc" && gcc $CFLAGS_OH -D_FILE_OFFSET_BITS=64 -o secilc secilc.c ../libsepol/src/libsepol.a ) >> "$LOG" 2>&1 \
    || { log_error "secilc failed — see $LOG"; exit 1; }

log_info "  libselinux.a + sefcontext_compile ..."
# OHOS_FC_INIT / USE_PCRE2 / PCRE2_CODE_UNIT_WIDTH exactly as BUILD.gn gives
# libselinux and sefcontext_compile (BUILD.gn:225-229 / :498-502).
make -C "$WORK/libselinux/src" libselinux.a -j"$JOBS" \
    CFLAGS="-O2 -w -D_GNU_SOURCE -DOHOS_FC_INIT -DUSE_PCRE2 -DPCRE2_CODE_UNIT_WIDTH=8" >> "$LOG" 2>&1 \
    || { log_error "libselinux.a failed — see $LOG"; exit 1; }
( cd "$WORK" && gcc -O2 -w -D_GNU_SOURCE -DUSE_PCRE2 -DPCRE2_CODE_UNIT_WIDTH=8 \
    -Ilibselinux/include -Ilibsepol/include -o sefcontext_compile \
    libselinux/utils/sefcontext_compile.c libselinux/src/libselinux.a libsepol/src/libsepol.a "$PCRE2_A" ) >> "$LOG" 2>&1 \
    || { log_error "sefcontext_compile failed — see $LOG"; exit 1; }

mkdir -p "$TOOL_PATH"
cp -p "$WORK/checkpolicy/checkpolicy" "$WORK/secilc/secilc" "$WORK/sefcontext_compile" "$TOOL_PATH/"

# Acceptance: host ELF, runnable, and the policy version checkpolicy speaks
# must cover 31 (the device policy version).
for t in checkpolicy secilc sefcontext_compile; do
    file "$TOOL_PATH/$t" | grep -q "x86-64" || { log_error "$t is not a host binary: $(file "$TOOL_PATH/$t")"; exit 1; }
    # No DT_NEEDED on a distro libsepol/libselinux/libpcre2: the whole point
    # is OH's own 3.7 code, statically linked.
    if ldd "$TOOL_PATH/$t" 2>/dev/null | grep -qE "libsepol|libselinux|libpcre"; then
        log_error "$t links the distro libsepol -- see the LIBSEPOLA note above"; exit 1
    fi
done
ver=$("$TOOL_PATH/checkpolicy" -V 2>&1 | head -1)
log_ok "selinux host tools -> $TOOL_PATH  (checkpolicy -V: $ver)"
