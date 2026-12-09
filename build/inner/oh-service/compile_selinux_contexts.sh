#!/bin/bash
# ============================================================================
# compile_selinux_contexts.sh — SELinux context files (file_contexts et al.)
# for rk3568, built WITHOUT the OH GN/ninja graph.
# ============================================================================
#
# WHY THIS SCRIPT EXISTS
# ----------------------
# file_contexts had not been rebuilt since 2026-04-30 (obj/base/security/
# selinux_adapter/file_contexts, md5 4dd309ad, 621 lines) even though patches
# under src/ohos_patches/.../sepolicy/ kept adding rules to its sources.  Every
# ~/bkup snapshot between 2026-07-31 and 2026-09-02 carries the same stale
# 41557-byte copy.  build/inner/apply_ohos_patches.sh already records one
# consequence: "file_contexts.patch 的 /system/bin/zygote 标签已静默失效数月".
# The reason no one noticed is that deploy pins the load-bearing label by hand
# (deploy_all_init.sh / deploy_update.sh P4: chcon appspawn_exec on
# /system/bin/zygote), so the stale file never broke boot.
#
# build_ohos_service.sh used to hard-refuse --target=build_contexts, with the
# remedy spelled out in its own comment: "Port it the way
# compile_selinux_policy.sh was ported (out-of-graph + offline verification)".
# This script is that port.
#
# WHAT IT REPRODUCES
# ------------------
# action("build_contexts") in base/security/selinux_adapter/BUILD.gn, which
# runs scripts/build_contexts.py with --depfile/--output-file/
# --sepolicy-dir-lists/--dst-dir/--tool-path/--policy-file/--source-root-dir/
# --policy_dir_list/--components, and declares deps = [":build_policy"].
# The GN argument values are re-derived from out/<product>/args.gn exactly as
# BUILD.gn would, so the script stays honest if the product config changes.
#
# CWD MATTERS: build_contexts.py:341 resolves ./clang_x64/thirdparty/pcre2/
# relative to the working directory (LD_LIBRARY_PATH for sefcontext_compile),
# and sepolicy_dir_lists is rebased against root_build_dir.  Both require
# cwd == $OH_OUT, same constraint compile_selinux_policy.sh documents.
#
# OUTPUT
#   out/oh-service/file_contexts        (the deployable artifact)
#   out/logs/selinux-contexts/          (work dir: the other context files,
#                                        file_contexts.bin, build log)
#
# The work dir deliberately lives under out/logs/, NOT under out/oh-service/:
# out/oh-service/ is an artifact directory and must stay flat (CLAUDE.md
# "本机 out/ 子目录内部扁平化").  compile_selinux_policy.sh puts its work tree
# in out/oh-service/selinux/ and that is exactly how ~85 MB of intermediates
# ended up mixed in with the artifacts.
#
# NOT deployed by this script.  file_contexts is pushed by deploy_all_init.sh
# P11 / deploy_update.sh P11 together with the matching policy.31.
#
# Usage: via build/build_ohos_service.sh --target=build_contexts
# ============================================================================
set -e

if [ "$BUILD_INNER_INVOKED" != "1" ]; then
    echo "ERROR: helper script - invoke via build/build_ohos_service.sh --target=build_contexts" >&2
    exit 2
fi

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
source "$SCRIPT_DIR/../../config.sh"

OH_OUT="$OH_ROOT/out/$OH_PRODUCT_NAME"
SELINUX_SRC="$OH_ROOT/base/security/selinux_adapter"
BUILD_SCRIPT="$SELINUX_SRC/scripts/build_contexts.py"
TOOL_PATH="$OH_OUT/clang_x64/thirdparty/selinux"
PYTHON="$OH_ROOT/prebuilts/python/linux-x86/current/bin/python3"

POLICY_WORK="$ADAPTER_OUT/oh-service/selinux"          # compile_selinux_policy.sh work dir
WORK="$ADAPTER_OUT/logs/selinux-contexts"
OUT_CONTEXTS="$ADAPTER_OUT/oh-service/file_contexts"
# Factory file_contexts of the target device (read back with hdc file recv).
# Required: the line-count floor and the delta report are taken from it.  The
# former hard-coded floor (618 lines) was the rk3568 factory file; DAYU600 ships
# 671 lines, so a fixed number cannot serve both (2026-11-05).
CONTEXTS_BASELINE="${SELINUX_CONTEXTS_BASELINE:-}"

# ---------------------------------------------------------------------------
# 1. Preconditions.  Fail loudly and specifically — a silently missing tool
#    would otherwise surface as an opaque python traceback.
# ---------------------------------------------------------------------------
log_info "compile_selinux_contexts: OH_ROOT=$OH_ROOT product=$OH_PRODUCT_NAME"

[ -f "$BUILD_SCRIPT" ] || { log_error "missing $BUILD_SCRIPT (OH source not patched/synced?)"; exit 1; }
[ -x "$PYTHON" ]       || { log_error "missing OH prebuilt python at $PYTHON"; exit 1; }
# 2026-09-18: rebuilt on demand from OH's own selinux sources
# (compile_selinux_host_tools.sh) -- see compile_selinux_policy.sh for why.
if [ ! -x "$TOOL_PATH/sefcontext_compile" ]; then
    log_info "host sefcontext_compile missing under $TOOL_PATH -- building it"
    bash "$SCRIPT_DIR/compile_selinux_host_tools.sh" || true
fi
[ -x "$TOOL_PATH/sefcontext_compile" ] || {
    log_error "missing host tool $TOOL_PATH/sefcontext_compile"
    log_error "It comes from selinux:sefcontext_compile(\$host_toolchain) (BUILD.gn external_deps)."
    log_error "Host binaries survive across builds; if the tree was cleaned it must be rebuilt first."
    exit 1
}
[ -f "$OH_OUT/args.gn" ] || { log_error "missing $OH_OUT/args.gn — cannot derive build_variant"; exit 1; }

# ---------------------------------------------------------------------------
# 2. deps = [":build_policy"] — build_contexts.py needs a policy binary for
#    build_sehap_contexts().  GN points --policy-file at target_out_dir/
#    policy.31 (the build_policy output, NOT the developer variant), so the
#    equivalent here is compile_selinux_policy.sh's work-dir policy.31.
# ---------------------------------------------------------------------------
if [ ! -f "$POLICY_WORK/policy.31" ]; then
    log_info "policy.31 work artifact absent — running compile_selinux_policy.sh first (GN deps)"
    bash "$SCRIPT_DIR/compile_selinux_policy.sh"
fi
[ -f "$POLICY_WORK/policy.31" ] || { log_error "still no $POLICY_WORK/policy.31 after policy build"; exit 1; }

# ---------------------------------------------------------------------------
# 3. Derive the GN argument values from out/<product>/args.gn, exactly as
#    BUILD.gn's action("build_contexts") would.
# ---------------------------------------------------------------------------
gn_arg() {  # $1 = arg name; echoes the string value, empty if unset
    sed -n "s/^[[:space:]]*$1[[:space:]]*=[[:space:]]*\"\(.*\)\"[[:space:]]*$/\1/p" "$OH_OUT/args.gn" | tail -1
}

COMPONENTS="$(gn_arg selinux_adapter_components)"
[ -n "$COMPONENTS" ] || COMPONENTS="default"    # selinux.gni

BUILD_PATH="$(gn_arg selinux_adapter_build_path)"
[ -n "$BUILD_PATH" ] || BUILD_PATH="default"    # selinux.gni

# BUILD.gn action("build_contexts"): when the build path is the default,
# OHOS_PRODUCT_DIR is appended; otherwise the configured path is used as-is.
OHOS_PRODUCT_DIR="base/security/selinux_adapter/sepolicy/ohos_product"
if [ "$BUILD_PATH" = "default" ]; then
    POLICY_DIR_LIST="default:$OHOS_PRODUCT_DIR"
else
    POLICY_DIR_LIST="$BUILD_PATH"
fi

# 2026-11-05 (wukong100): reproduce the rest of action("build_contexts")'s
# argument construction (same rules as compile_selinux_policy.sh).
# (a) --sepolicy-dir-lists = sepolicy + every selinux_adapter_build_path entry.
SEPOLICY_DIR_LISTS="$(realpath --relative-to="$OH_OUT" "$SELINUX_SRC/sepolicy")"
if [ "$BUILD_PATH" != "default" ]; then
    IFS=':' read -ra _BP_ITEMS <<< "$BUILD_PATH"
    for _bp in "${_BP_ITEMS[@]}"; do
        [ -d "$OH_ROOT/$_bp" ] || { log_error "selinux_adapter_build_path entry missing: $OH_ROOT/$_bp"; exit 1; }
        SEPOLICY_DIR_LISTS="$SEPOLICY_DIR_LISTS:$(realpath --relative-to="$OH_OUT" "$OH_ROOT/$_bp")"
    done
fi
# (b) selinux_adapter_contexts_extra_args, split on spaces.
CTX_EXTRA_STR="$(gn_arg selinux_adapter_contexts_extra_args)"
[ -n "$CTX_EXTRA_STR" ] || CTX_EXTRA_STR="default"   # selinux.gni
CTX_EXTRA_ARGS=()
if [ "$CTX_EXTRA_STR" != "default" ]; then
    read -ra CTX_EXTRA_ARGS <<< "$CTX_EXTRA_STR"
fi
# (c) special selinux gni not reproduced -> refuse.
SPECIAL_GNI="$(gn_arg selinux_adapter_special_build_selinux_gni_path)"
if [ -n "$SPECIAL_GNI" ]; then
    log_error "selinux_adapter_special_build_selinux_gni_path is set ($SPECIAL_GNI); this script does"
    log_error "  not reproduce the special gni (selinux_build_path_ext / special scripts) -- refusing"
    exit 1
fi

log_info "  components=$COMPONENTS  policy_dir_list=$POLICY_DIR_LIST"
log_info "  sepolicy_dir_lists=$SEPOLICY_DIR_LISTS  contexts_extra_args=[${CTX_EXTRA_ARGS[*]}]"

# ---------------------------------------------------------------------------
# 4. Compile.  Work dir is cleaned first, behind a path whitelist so a bad
#    ADAPTER_OUT can never turn this into an rm -rf of something else.
# ---------------------------------------------------------------------------
case "$WORK" in
    "$ADAPTER_OUT"/logs/selinux-contexts) rm -rf "$WORK" ;;
    *) log_error "refusing to clean unexpected WORK path: $WORK"; exit 1 ;;
esac
mkdir -p "$WORK" "$ADAPTER_OUT/oh-service"

BUILD_LOG="$WORK/build_contexts.log"
log_info "Running build_contexts.py (cwd=$OH_OUT) -> $WORK"

set +e
( cd "$OH_OUT" && "$PYTHON" "$BUILD_SCRIPT" \
    --depfile            "$WORK/build_contexts.d" \
    --output-file        "$WORK/build_contexts.txt" \
    --sepolicy-dir-lists "$SEPOLICY_DIR_LISTS" \
    --dst-dir            "$WORK/" \
    --tool-path          "$TOOL_PATH/" \
    --policy-file        "$POLICY_WORK/policy.31" \
    --source-root-dir    "$OH_ROOT/" \
    --policy_dir_list    "$POLICY_DIR_LIST" \
    --components         "$COMPONENTS" \
    "${CTX_EXTRA_ARGS[@]}" ) > "$BUILD_LOG" 2>&1
RC=$?
set -e

if [ "$RC" -ne 0 ]; then
    log_error "build_contexts.py failed (rc=$RC). First diagnostic lines:"
    grep -m 10 -E 'ERROR|error|Traceback' "$BUILD_LOG" | sed 's/^/    /' >&2
    log_error "Full log: $BUILD_LOG"
    log_error "A redefinition error means two sepolicy dirs label the same path differently;"
    log_error "check the newest patch under src/ohos_patches/.../sepolicy/ first."
    exit 1
fi
log_ok "build_contexts.py finished"

SRC_CONTEXTS="$WORK/file_contexts"
[ -f "$SRC_CONTEXTS" ] || { log_error "expected artifact missing: $SRC_CONTEXTS"; exit 1; }

# ---------------------------------------------------------------------------
# 5. Offline verification BEFORE the artifact is published.  A context file
#    that silently lost an adapter rule is exactly the failure this script was
#    written to end, so a missing rule is fatal here, not a warning.
# ---------------------------------------------------------------------------
VERIFY_FAIL=0

# 5a. sefcontext_compile ran inside build_contexts.py; its output proves the
#     file parses as a valid context spec.
if [ -f "$WORK/file_contexts.bin" ]; then
    log_ok "file_contexts.bin produced (sefcontext_compile accepted the file)"
else
    log_error "file_contexts.bin missing — sefcontext_compile did not accept the file"
    VERIFY_FAIL=1
fi

NEW_LINES="$(wc -l < "$SRC_CONTEXTS")"
if [ -z "$CONTEXTS_BASELINE" ] || [ ! -f "$CONTEXTS_BASELINE" ]; then
    log_error "SELINUX_CONTEXTS_BASELINE not set or missing ('$CONTEXTS_BASELINE') -- read the device's"
    log_error "  /system/etc/selinux/targeted/contexts/file_contexts back and point the variable at it"
    VERIFY_FAIL=1
else
    BASE_LINES="$(wc -l < "$CONTEXTS_BASELINE")"
    if [ "$NEW_LINES" -lt "$BASE_LINES" ]; then
        log_error "file_contexts has $NEW_LINES lines, fewer than the $BASE_LINES-line factory baseline"
        VERIFY_FAIL=1
    else
        log_ok "line count $NEW_LINES >= $BASE_LINES (factory baseline $(md5sum "$CONTEXTS_BASELINE" | cut -c1-8))"
    fi
    log_info "delta vs factory file_contexts (> = added by this build, < = dropped):"
    diff <(sort "$CONTEXTS_BASELINE") <(sort "$SRC_CONTEXTS") | grep -E '^[<>]' | sed 's/^/    /' || true
fi

# 5b. Every rule our own patches add must survive into the built file.  The
#     expected set is derived from src/ohos_patches/ at run time — hard-coding it
#     here would rot the same way the stale artifact did.
# 2026-11-05: the expected rules come only from the inputs that actually
# reach the build -- (1) the whole files apply_ohos_patches.sh P3 copies in (zz_adapter_*/.../
# file_contexts) and (2) the lines ADDED by every file_contexts.patch (the patch
# channel is authoritative for files that also exist upstream).  A stale whole-file
# copy of a patched file (the retired appspawn/system/file_contexts) must not
# define the expectation.
# T131 (2026-11-26, #129 review): a rule counts as present only when the WHOLE rule -- path regex, optional file
# type and context -- is a line of the built file, whitespace normalised (fields joined by one space, as file_contexts
# separates them by any run of blanks).  The former check looked for the path field as a substring anywhere in the
# file, so a longer path (/system/bin/zygote inside /system/bin/zygote_launcher) or the same path with another
# context passed.  verify_adapter_rules is a function so tool/tests/host_contexts_rule_presence_test.py can run it.
# T131 r2 (#273 review): the whole section is called via `if verify_adapter_rules`, which turns `set -e` OFF
# inside the function and everything it calls, so it must NOT rely on errexit: every find/grep/awk/sed rc is checked
# explicitly, extraction goes through a real file (not a process substitution whose rc is discarded), the source dir
# must exist, and an empty expected-rule set is a hard failure (never a vacuous pass).
adapter_contexts_rules() {  # patch-sepolicy-dir adapter-root -> "<source>\t<rule>" lines; rc!=0 on any discovery/extraction error
    local f lines rc list
    # (1) whole adapter files apply_ohos_patches.sh P3 copies in
    list="$(find "$1" -path '*/zz_adapter_*' -name 'file_contexts' -type f 2>/dev/null)" || return 1
    while IFS= read -r f; do
        [ -n "$f" ] || continue
        lines="$(grep -h '^/' "$f")"; rc=$?
        [ "$rc" -le 1 ] || return 1            # 0 = rule lines, 1 = none (fine), >=2 = grep error
        [ -n "$lines" ] || continue
        printf '%s\n' "$lines" | awk -v src="${f#$2/}" '{ print src "\t" $0 }' || return 1
    done <<EOF
$(printf '%s\n' "$list" | sort)
EOF
    # (2) lines ADDED by every file_contexts.patch (authoritative for files that also exist upstream)
    list="$(find "$1" -name 'file_contexts.patch' -type f 2>/dev/null)" || return 1
    while IFS= read -r f; do
        [ -n "$f" ] || continue
        lines="$(grep -h '^+/' "$f")"; rc=$?
        [ "$rc" -le 1 ] || return 1
        [ -n "$lines" ] || continue
        printf '%s\n' "$lines" | sed 's/^+//' | awk -v src="${f#$2/}" '{ print src "\t" $0 }' || return 1
    done <<EOF
$(printf '%s\n' "$list" | sort)
EOF
}
verify_adapter_rules() {  # built-file_contexts patch-sepolicy-dir adapter-root -> rc 0 all present; RULE_TOTAL / RULE_MISSING set
    local built=$1 patch_dir=$2 adapter_root=$3 norm rules pf rule want grc
    RULE_TOTAL=0; RULE_MISSING=0
    [ -r "$built" ] || { log_error "built file_contexts not readable: $built"; return 1; }
    [ -d "$patch_dir" ] || { log_error "adapter sepolicy dir absent: $patch_dir — cannot verify adapter rules"; return 1; }
    norm="$(mktemp)" || return 1
    rules="$(mktemp)" || { rm -f "$norm"; return 1; }
    # normalise the built file; a failed awk must not be mistaken for an empty (vacuous) file
    if ! awk '!/^[[:space:]]*(#|$)/ { $1 = $1; print }' "$built" > "$norm"; then
        log_error "failed to normalise the built file_contexts: $built"; rm -f "$norm" "$rules"; return 1
    fi
    # extract the expected rules to a file -- NOT `< <(...)`, whose exit status would be lost
    if ! adapter_contexts_rules "$patch_dir" "$adapter_root" > "$rules"; then
        log_error "failed to extract the expected adapter rules from $patch_dir"; rm -f "$norm" "$rules"; return 1
    fi
    while IFS=$'\t' read -r pf rule; do
        case "$rule" in ''|'#'*) continue ;; esac
        if ! want="$(printf '%s\n' "$rule" | awk '{ $1 = $1; print }')"; then
            log_error "failed to normalise an expected adapter rule: $rule"; rm -f "$norm" "$rules"; return 1
        fi
        [ -n "$want" ] || continue
        RULE_TOTAL=$((RULE_TOTAL+1))
        grep -qxF -- "$want" "$norm"; grc=$?
        if [ "$grc" -eq 1 ]; then
            log_error "adapter rule missing from built file_contexts (as a whole rule): $rule"
            log_error "  (source: $pf)"
            RULE_MISSING=$((RULE_MISSING+1))
        elif [ "$grc" -ne 0 ]; then
            log_error "grep failed while checking rule presence (rc=$grc): $rule"; rm -f "$norm" "$rules"; return 1
        fi
    done < "$rules"
    rm -f "$norm" "$rules"
    if [ "$RULE_TOTAL" -eq 0 ]; then
        log_error "no adapter file_contexts rules were discovered in $patch_dir — refusing a vacuous pass"
        return 1
    fi
    [ "$RULE_MISSING" -eq 0 ]
}
PATCH_SEPOLICY="$ADAPTER_ROOT/src/ohos_patches/base/security/selinux_adapter/sepolicy"
if verify_adapter_rules "$SRC_CONTEXTS" "$PATCH_SEPOLICY" "$ADAPTER_ROOT"; then
    log_ok "all $RULE_TOTAL adapter file_contexts rules present in the built file (whole rules)"
else
    log_error "adapter rule presence check failed ($RULE_MISSING of $RULE_TOTAL missing, or a source/extraction error) — sources not picked up"
    VERIFY_FAIL=1
fi

if [ "$VERIFY_FAIL" -ne 0 ]; then
    log_error "compile_selinux_contexts: verification FAILED — artifact NOT published"
    log_error "Candidate left for inspection at $SRC_CONTEXTS"
    exit 1
fi

# ---------------------------------------------------------------------------
# 6. Publish + report the delta against whatever is currently deployed from
#    out/oh-service/.  A difference is a finding to read, not an error: it is
#    the whole point of running this after five months of drift.
# ---------------------------------------------------------------------------
if [ -f "$OUT_CONTEXTS" ]; then
    OLD_MD5="$(md5sum "$OUT_CONTEXTS" | cut -d' ' -f1)"
    if diff -q "$OUT_CONTEXTS" "$SRC_CONTEXTS" >/dev/null 2>&1; then
        log_ok "identical to the current out/oh-service/file_contexts (md5 $OLD_MD5)"
    else
        log_warn "differs from the current out/oh-service/file_contexts (old md5 $OLD_MD5):"
        diff "$OUT_CONTEXTS" "$SRC_CONTEXTS" | head -40 | sed 's/^/    /'
    fi
fi

cp "$SRC_CONTEXTS" "$OUT_CONTEXTS"
NEW_MD5="$(md5sum "$OUT_CONTEXTS" | cut -d' ' -f1)"
NEW_SIZE="$(stat -c %s "$OUT_CONTEXTS")"
log_ok "file_contexts -> $OUT_CONTEXTS  size=$NEW_SIZE  md5=$NEW_MD5  lines=$NEW_LINES"

log_ok "compile_selinux_contexts complete"
log_warn "NOT deployed. file_contexts ships with the matching policy.31 —"
log_warn "deploy_all_init.sh P11, or"
log_warn "deploy_update.sh --only-files=policy.31,file_contexts."
