#!/bin/bash
# === GUARD: internal helper, do not invoke directly ===
if [ "${BUILD_INNER_INVOKED}" != "1" ]; then
    echo "[GUARD] $(basename "$0") is an internal helper — invoke via build_dex2oat.sh (host path)." >&2
    echo "[GUARD] Escape hatch (tests/debug only): BUILD_INNER_INVOKED=1 bash $(basename "$0")" >&2
    exit 2
fi
# === END GUARD ===
# ============================================================================
# cr6_stage_host_header.sh -- READ-ONLY guard: before a HOST dex2oat build, verify
# that the adapter oh_probe.h already staged in the AOSP tree matches the adapter
# source (CR-6).
#
# Why: build_dex2oat.sh's host path forwards straight to Soong
# (inner/compile_dex2oat_host.sh), which compiles whatever
# system/logging/liblog/include/log/oh_probe.h is already staged. oh_probe.h is
# staged by restore_after_sync.sh (apply_aosp_native_patches.sh,
# apply_bionic_runtime_patches, BR_COPIES). After an adapter-only edit of
# oh_probe.h *without* a re-run of restore, the stale staged copy would still
# expand OH_PROBE to the device body -- which references oh_adapter_probe_on(),
# a symbol only the on-device (patched) liblog exports -- and the host libart
# link would break again (the very failure CR-6 fixes).
#
# This guard does NOT write: restore (the one-key-restore invariant) is the sole,
# already-hardened stager. The guard only compares and, on any mismatch, refuses
# fail-closed and tells the caller to re-run restore. That removes the entire
# write-safety surface (symlink/hardlink/mode/ownership/atomicity) a self-staging
# helper would carry, and never treats an unverifiable header as fresh.
#
# Needs ADAPTER_ROOT and AOSP_ROOT in scope (build/config.sh sets both).
# Exit: 0 staged == source; 1 differs / missing / unreadable / not an AOSP tree;
# 2 invoked without BUILD_INNER_INVOKED. DRY_RUN=1 downgrades a refusal to a
# warning (a dry run compiles nothing), but still reports what a real run would do.
# ============================================================================
set -euo pipefail
unset CDPATH  # never let CDPATH redirect any later `cd` to a different checkout

: "${ADAPTER_ROOT:?cr6_stage_host_header: ADAPTER_ROOT not set}"
: "${AOSP_ROOT:?cr6_stage_host_header: AOSP_ROOT not set}"
DRY_RUN="${DRY_RUN:-0}"

# log_* may come from config.sh; fall back to plain echo when run standalone (tests).
type log_info  >/dev/null 2>&1 || log_info()  { echo "[INFO]  $*"; }
type log_ok    >/dev/null 2>&1 || log_ok()    { echo "[OK]    $*"; }
type log_warn  >/dev/null 2>&1 || log_warn()  { echo "[WARN]  $*"; }
type log_error >/dev/null 2>&1 || log_error() { echo "[ERROR] $*" >&2; }

# Resolve AOSP_ROOT to its physical path once, so this guard and the later `cd` in
# compile_dex2oat_host.sh check and build the SAME tree (a `link/../aosp` can't make them
# diverge). cd -P + pwd -P also neutralizes CDPATH for this resolution.
AOSP_PHYS="$(cd -P "$AOSP_ROOT" 2>/dev/null && pwd -P || true)"
if [ -z "$AOSP_PHYS" ] || [ ! -d "$AOSP_PHYS" ]; then
    log_error "CR-6 host-header guard: AOSP_ROOT does not resolve to a directory ($AOSP_ROOT)"
    exit 1
fi
SRC="$ADAPTER_ROOT/src/framework/app-bridge/liblog-hilog/include/log/oh_probe.h"
DST="$AOSP_PHYS/system/logging/liblog/include/log/oh_probe.h"
HINT="run build/restore_after_sync.sh first"

# the adapter source must be a plain regular file (not a FIFO/dir/device).
if [ ! -f "$SRC" ] || [ -p "$SRC" ]; then
    log_error "CR-6 host-header guard: adapter source missing or not a regular file at $SRC"
    exit 1
fi
if [ ! -f "$AOSP_PHYS/build/envsetup.sh" ]; then
    log_error "CR-6 host-header guard: $AOSP_PHYS is not an AOSP checkout (no build/envsetup.sh); $HINT"
    exit 1
fi

# refuse() -> exit 1, but in a dry run (no compile) only warn and report.
refuse() {
    if [ "$DRY_RUN" = "1" ]; then
        log_warn "CR-6 host-header guard (dry-run): $1; a real host build would refuse ($HINT)"
        exit 0
    fi
    log_error "CR-6 host-header guard: $1; $HINT"
    exit 1
}

if [ ! -e "$DST" ]; then
    refuse "staged oh_probe.h is missing at $DST"
fi
if [ ! -f "$DST" ] || [ -p "$DST" ]; then
    refuse "staged oh_probe.h at $DST is not a regular file"
fi

# cmp rc: 0 identical, 1 differ, >1 error (e.g. unreadable). Capture without set -e aborting.
# `command` ignores an exported cmp function; `--` stops a path like a '-vendor' ADAPTER_ROOT
# being parsed as an option.
rc=0
command cmp -s -- "$SRC" "$DST" || rc=$?
case "$rc" in
    0) log_ok "CR-6 host-header guard: staged oh_probe.h matches the adapter source" ; exit 0 ;;
    1) refuse "staged oh_probe.h at $DST differs from the adapter source" ;;
    *) refuse "staged oh_probe.h at $DST could not be read/compared (cmp rc $rc) — not treating it as fresh" ;;
esac
