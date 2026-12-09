#!/bin/bash
# ============================================================================
# compile_selinux_policy.sh — SELinux binary policy (policy.31) for the OH
# product named by OH_PRODUCT_NAME (config.sh; wukong100 / DAYU600 since
# 2026-11-05, rk3568 before), built WITHOUT the OH GN/ninja graph.  The rk3568
# history below is kept as the record of why this script exists.
# ============================================================================
#
# WHY THIS SCRIPT EXISTS
# ----------------------
# Until 2026-07-30 the policy was produced by the ordinary OH build
# (`build.sh --build-target build_policy`); ~/oh/out/rk3568/.ninja_log still
# carries that edge (obj/base/security/selinux_adapter/build_policy.stamp,
# last run 2026-07-30 13:23).  There never was a standalone recipe: a grep over
# doc/ for policy.31 / secilc / checkpolicy / build_policy returns zero hits,
# and bkup/ has none either.
#
# That route is now unavailable: a full `gn gen` fails tree-wide with
#     //build/config/ not allow import other gni :
#     //device/board/hihope/rk3568/config.gni      (BUILDCONFIG.gn:731)
# and the failed regeneration replaced out/rk3568/build.ninja with the 604-byte
# regeneration stub, so there is no graph left to reuse either (grep for
# selinux_adapter in build.ninja: 0 hits).  This script therefore drives the
# same python entry point the GN action drives, with the same arguments.
#
# WHAT THE GN ACTION ACTUALLY DOES  (base/security/selinux_adapter/BUILD.gn)
# -------------------------------------------------------------------------
#   BUILD.gn:440   action("build_policy")
#   BUILD.gn:466   script = "scripts/build_policy.py"
#   BUILD.gn:469-  args = --depfile / --output-file / --sepolicy-dir-lists /
#                         --dst-file / --tool-path / --source-root-dir /
#                         --policy_dir_list / --debug-version /
#                         --updater-version / --components
#   BUILD.gn:24-26 tool_path = <root_build_dir>/clang_${host_cpu}/thirdparty/selinux/
#   BUILD.gn:441-447  debug_version: "user" -> disable, otherwise enable
#                     (out/rk3568/args.gn has build_variant = "root")
#   BUILD.gn:449   updater_version = "disable"
#   BUILD.gn:459-462  policy_dir_list = selinux_adapter_build_path (default) +
#                     ":" + OHOS_PRODUCT_DIR
#   selinux.gni:16 OHOS_PRODUCT_DIR = base/security/selinux_adapter/sepolicy/ohos_product
#
# and underneath (scripts/build_policy_api.py):
#   :137  m4 -s --fatal-warnings -D build_with_debug=<..> -D build_with_updater=<..>
#         [-D build_with_developer=enable] <all .te/.spt/... files>  > <x>.conf
#   :150  <tool_path>/checkpolicy <x>.conf -M -C -c 31 -o <x>.cil
#   :286  <tool_path>/secilc <vendor.cil> <system.cil> -m -M true -G -c 31 -O
#         -f /dev/null -o policy.31
#   :573  main() runs TWO passes concurrently: the real one into <dst dir>/ and
#         a "pre_check" one with build_with_debug flipped into <dst dir>/pre_check/.
#         Each pass builds both a normal and a developer (-D build_with_developer)
#         variant, so four policy.31 files are produced in total.
#
# WHICH policy.31 IS THE DEPLOYABLE ONE
# -------------------------------------
#   BUILD.gn:875-890  ohos_prebuilt_etc("build_sepolicy") installs to
#   system/etc/selinux/targeted/policy/.  For components == "default" and
#   selinux_adapter_support_developer_mode == false (the rk3568 case) it takes
#   *** <target_out_dir>/developer/policy.31 ***, NOT <target_out_dir>/policy.31.
#   Verified 2026-08-05: obj/base/security/selinux_adapter/developer/policy.31
#   md5 a7ab6db7093c7b2917923c69e6551cd9 == the packaged
#   packages/phone/system/etc/selinux/targeted/policy/policy.31, while the
#   sibling obj/.../policy.31 (md5 27a07c41...) is a different file.
#
# The build is fully relocatable: build_policy_api.py derives every output path
# from dirname(--dst-file), so pointing --dst-file into adapter/out/ leaves
# ~/oh/out/ untouched.
#
# Run location: Linux x86_64 cross-compile host (requires OH_ROOT and AOSP_ROOT) (invoked via build/build_ohos_service.sh).
# Output:  out/oh-service/policy.31          (the deployable artifact)
#          out/oh-service/selinux/           (full working tree + verification)
# NOT deployed by this script.  policy.31 is boot-critical; see
# deploy/DEPLOY_SOP.md before it ever reaches a device.
# ============================================================================
set -e

if [ "$BUILD_INNER_INVOKED" != "1" ]; then
    echo "ERROR: helper script - invoke via build/build_ohos_service.sh --target=build_policy" >&2
    exit 2
fi

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
source "$SCRIPT_DIR/../../config.sh"

OH_OUT="$OH_ROOT/out/$OH_PRODUCT_NAME"
SELINUX_SRC="$OH_ROOT/base/security/selinux_adapter"
BUILD_SCRIPT="$SELINUX_SRC/scripts/build_policy.py"
TOOL_PATH="$OH_OUT/clang_x64/thirdparty/selinux"
PYTHON="$OH_ROOT/prebuilts/python/linux-x86/current/bin/python3"
# Baseline for the header/size and appspawn-rule cross-checks.  A --build-target
# OH build has no packages/phone/... tree, so the check would be skipped; pass
# the factory policy.31 read back from the device instead (2026-11-05):
#   SELINUX_POLICY_BASELINE=<dir>/policy.31
BASELINE="${SELINUX_POLICY_BASELINE:-$OH_OUT/packages/phone/system/etc/selinux/targeted/policy/policy.31}"

WORK="$ADAPTER_OUT/oh-service/selinux"
OUT_POLICY="$ADAPTER_OUT/oh-service/policy.31"
# Verification runs in a private per-run directory (mktemp -d under VERIFY_ROOT),
# so overlapping builds never share a candidate, a factory copy or a gate result;
# $WORK/verify is a symlink to the latest run's directory, for readers.
VERIFY_ROOT="$ADAPTER_OUT/oh-service/selinux-verify"

# The factory baseline must not be one of this build's own files (the work dir,
# any run's verify dir, the candidate): the gate would compare the policy with
# itself.  Checked whether or not the path exists yet (the candidate is written
# later): the deepest existing ancestor is resolved, the rest appended as is; a
# "." or ".." in that rest cannot be resolved lexically and is refused.
resolve_path() {
    local p="$1" rest=""
    case "$p" in /*) ;; *) p="$PWD/$p" ;; esac
    local s=/
    while [ "${p#*//}" != "$p" ]; do p="${p//$s$s/$s}"; done   # "a//b" is "a/b" (a variable: bash 3.2 keeps "\/")
    [ "$p" = / ] || p="${p%/}"
    while [ ! -e "$p" ] && [ ! -L "$p" ]; do
        rest="/${p##*/}$rest"
        p="${p%/*}"
        [ -n "$p" ] || p=/
    done
    case "$rest/" in */./*|*/../*) return 1 ;; esac
    p=$(readlink -f "$p") || return 1
    printf '%s%s\n' "${p%/}" "$rest"
}
BASE_REAL=$(resolve_path "$BASELINE") || { log_error "cannot resolve the factory baseline $BASELINE — refusing"; exit 1; }
for d in "$WORK" "$VERIFY_ROOT"; do
    d_real=$(resolve_path "$d") || { log_error "cannot resolve $d — refusing"; exit 1; }
    case "$BASE_REAL/" in
        "$d_real"/*) log_error "factory baseline $BASELINE resolves into this build's own $d ($BASE_REAL) — refusing"; exit 1 ;;
    esac
done

# ---------------------------------------------------------------------------
# 1. Preconditions.  Fail loudly and specifically — a silently missing tool
#    would otherwise surface as an opaque python traceback.
# ---------------------------------------------------------------------------
log_info "compile_selinux_policy: OH_ROOT=$OH_ROOT product=$OH_PRODUCT_NAME"

[ -f "$BUILD_SCRIPT" ] || { log_error "missing $BUILD_SCRIPT (OH source not patched/synced?)"; exit 1; }
[ -x "$PYTHON" ]       || { log_error "missing OH prebuilt python at $PYTHON"; exit 1; }
command -v m4 >/dev/null 2>&1 || { log_error "m4 not on PATH (build_policy_api.py:137 needs it)"; exit 1; }
# 2026-09-18: the host tools are rebuilt on demand from OH's own selinux
# sources (compile_selinux_host_tools.sh) -- the `--clean` of 2026-09 removed
# them and the targeted GN re-gen carries no host link edges to bring them back.
if [ ! -x "$TOOL_PATH/checkpolicy" ] || [ ! -x "$TOOL_PATH/secilc" ]; then
    log_info "host checkpolicy/secilc missing under $TOOL_PATH -- building them"
    bash "$SCRIPT_DIR/compile_selinux_host_tools.sh" || true
fi
for t in checkpolicy secilc; do
    [ -x "$TOOL_PATH/$t" ] || {
        log_error "missing host tool $TOOL_PATH/$t"
        log_error "These come from selinux:{checkpolicy,secilc}(\$host_toolchain) (BUILD.gn:507-510)."
        log_error "They are host binaries and survive across builds; if the tree was cleaned they"
        log_error "must be rebuilt before this script can run."
        exit 1
    }
done
[ -f "$OH_OUT/args.gn" ] || { log_error "missing $OH_OUT/args.gn — cannot derive build_variant"; exit 1; }

# ---------------------------------------------------------------------------
# 2. Derive the GN argument values from out/<product>/args.gn, exactly as
#    BUILD.gn would.  Reading args.gn (rather than hard-coding) keeps this
#    script honest if the product configuration changes.
# ---------------------------------------------------------------------------
gn_arg() {  # $1 = arg name; echoes the string value, empty if unset
    sed -n "s/^[[:space:]]*$1[[:space:]]*=[[:space:]]*\"\(.*\)\"[[:space:]]*$/\1/p" "$OH_OUT/args.gn" | tail -1
}
gn_bool() { # $1 = arg name; echoes true/false, empty if unset
    sed -n "s/^[[:space:]]*$1[[:space:]]*=[[:space:]]*\(true\|false\)[[:space:]]*$/\1/p" "$OH_OUT/args.gn" | tail -1
}

BUILD_VARIANT="$(gn_arg build_variant)"
[ -n "$BUILD_VARIANT" ] || BUILD_VARIANT="user"
# BUILD.gn:441-447
if [ "$BUILD_VARIANT" = "user" ]; then DEBUG_VERSION="disable"; else DEBUG_VERSION="enable"; fi

UPDATER_VERSION="disable"                       # BUILD.gn:449 (build_policy, not build_update_policy)

COMPONENTS="$(gn_arg selinux_adapter_components)"
[ -n "$COMPONENTS" ] || COMPONENTS="default"    # selinux.gni:20

BUILD_PATH="$(gn_arg selinux_adapter_build_path)"
[ -n "$BUILD_PATH" ] || BUILD_PATH="default"    # selinux.gni:19

DEV_MODE="$(gn_bool selinux_adapter_support_developer_mode)"
[ -n "$DEV_MODE" ] || DEV_MODE="false"          # selinux.gni:28

VENDOR_POLICY_VERSION="$(gn_arg selinux_adapter_vendor_policy_version)"
[ -n "$VENDOR_POLICY_VERSION" ] || VENDOR_POLICY_VERSION="40"   # selinux.gni:21

# BUILD.gn:451-462: when the build path is the default, OHOS_PRODUCT_DIR is
# appended; otherwise the configured path is used as-is.
OHOS_PRODUCT_DIR="base/security/selinux_adapter/sepolicy/ohos_product"   # selinux.gni:16
if [ "$BUILD_PATH" = "default" ]; then
    POLICY_DIR_LIST="default:$OHOS_PRODUCT_DIR"
else
    POLICY_DIR_LIST="$BUILD_PATH"
fi

# 2026-11-05 (wukong100): reproduce the rest of action("build_policy")'s
# argument construction.  rk3568 set none of these, wukong100 sets two of them
# (selinux_adapter_build_path with the Unisoc p7885 vendor dirs, and
# selinux_adapter_extra_args = "--product-args build_with_ohos=enable"); without
# them m4 leaves sml_block_file inside the domain.te neverallow and secilc
# rejects the vendor policy.
# (a) --sepolicy-dir-lists = sepolicy + every selinux_adapter_build_path entry,
#     each rebased against root_build_dir (BUILD.gn foreach/rebase_path).
SEPOLICY_DIR_LISTS="$(realpath --relative-to="$OH_OUT" "$SELINUX_SRC/sepolicy")"
if [ "$BUILD_PATH" != "default" ]; then
    IFS=':' read -ra _BP_ITEMS <<< "$BUILD_PATH"
    for _bp in "${_BP_ITEMS[@]}"; do
        [ -d "$OH_ROOT/$_bp" ] || { log_error "selinux_adapter_build_path entry missing: $OH_ROOT/$_bp"; exit 1; }
        SEPOLICY_DIR_LISTS="$SEPOLICY_DIR_LISTS:$(realpath --relative-to="$OH_OUT" "$OH_ROOT/$_bp")"
    done
fi
# (b) selinux_adapter_extra_args, split on spaces (BUILD.gn string_split " ").
EXTRA_ARGS_STR="$(gn_arg selinux_adapter_extra_args)"
[ -n "$EXTRA_ARGS_STR" ] || EXTRA_ARGS_STR="default"   # selinux.gni
EXTRA_ARGS=()
if [ "$EXTRA_ARGS_STR" != "default" ]; then
    read -ra EXTRA_ARGS <<< "$EXTRA_ARGS_STR"
fi
# (c) --vendor-policy-version only when components != default.
VENDOR_ARGS=()
if [ "$COMPONENTS" != "default" ]; then
    VENDOR_ARGS=(--vendor-policy-version "$VENDOR_POLICY_VERSION")
fi
# (d) A special selinux gni (selinux_build_path_ext, special scripts) is NOT
#     reproduced; refuse rather than emit a policy built from a different input
#     set than the product build would use.
SPECIAL_GNI="$(gn_arg selinux_adapter_special_build_selinux_gni_path)"
if [ -n "$SPECIAL_GNI" ]; then
    log_error "selinux_adapter_special_build_selinux_gni_path is set ($SPECIAL_GNI); this script does"
    log_error "  not reproduce the special gni (selinux_build_path_ext / special scripts) -- refusing"
    exit 1
fi
log_info "  special selinux gni: not set (selinux_build_path_ext not applicable)"

log_info "  build_variant=$BUILD_VARIANT -> debug_version=$DEBUG_VERSION"
log_info "  components=$COMPONENTS  support_developer_mode=$DEV_MODE"
log_info "  policy_dir_list=$POLICY_DIR_LIST"
log_info "  sepolicy_dir_lists=$SEPOLICY_DIR_LISTS"
log_info "  extra_args=[${EXTRA_ARGS[*]}]  vendor_args=[${VENDOR_ARGS[*]}]"

# ---------------------------------------------------------------------------
# 3. Compile.  cwd MUST be root_build_dir: build_policy_api.py:353 uses
#    os.getcwd() as the base for every relative .te path it hands to m4.
# ---------------------------------------------------------------------------
case "$WORK" in
    "$ADAPTER_OUT"/oh-service/selinux) rm -rf "$WORK" ;;
    *) log_error "refusing to clean unexpected WORK path: $WORK"; exit 1 ;;
esac
mkdir -p "$WORK" "$ADAPTER_OUT/oh-service" "$VERIFY_ROOT"
VERIFY=$(mktemp -d "$VERIFY_ROOT/run.XXXXXX") || { log_error "cannot create a verify dir under $VERIFY_ROOT"; exit 1; }
ln -sfn "$VERIFY" "$WORK/verify"
# Older runs' verify dirs are build artifacts: keep the newest 3, this run's
# included and never removed.  Only real directories named run.* directly under a
# VERIFY_ROOT that is not a symlink; names are read NUL-separated (a name with a
# newline is left alone); each removal is logged.
if [ -L "$VERIFY_ROOT" ]; then
    log_warn "$VERIFY_ROOT is a symlink — older verify dirs not pruned"
else
    if stat -c %Y "$VERIFY" >/dev/null 2>&1; then mtime() { stat -c %Y "$1"; }; else mtime() { stat -f %m "$1"; }; fi
    OLD_RUNS=""
    while IFS= read -r -d '' old; do
        [ "$old" != "$VERIFY" ] || continue
        case "$old" in *$'\n'*) log_warn "verify dir name with a newline left alone"; continue ;; esac
        m=$(mtime "$old") || continue
        OLD_RUNS+="$m $old"$'\n'
    done < <(find "$VERIFY_ROOT" -mindepth 1 -maxdepth 1 -type d -name 'run.*' -print0)
    printf '%s' "$OLD_RUNS" | sort -rn | tail -n +3 | while IFS= read -r l; do
        old="${l#* }"
        case "$old" in
            "$VERIFY") ;;
            "$VERIFY_ROOT"/run.?*) log_info "pruning old verify dir $old"; rm -rf -- "$old" ;;
        esac
    done
fi

BUILD_LOG="$WORK/build_policy.log"
log_info "Running build_policy.py (cwd=$OH_OUT) -> $WORK"

set +e
( cd "$OH_OUT" && "$PYTHON" "$BUILD_SCRIPT" \
    --depfile            "$WORK/build_policy.d" \
    --output-file        "$WORK/build_policy.txt" \
    --sepolicy-dir-lists "$SEPOLICY_DIR_LISTS" \
    --dst-file           "$WORK/policy.31" \
    --tool-path          "$TOOL_PATH/" \
    --source-root-dir    "$OH_ROOT/" \
    --policy_dir_list    "$POLICY_DIR_LIST" \
    --debug-version      "$DEBUG_VERSION" \
    --updater-version    "$UPDATER_VERSION" \
    --components         "$COMPONENTS" \
    "${VENDOR_ARGS[@]}" "${EXTRA_ARGS[@]}" ) > "$BUILD_LOG" 2>&1
RC=$?
set -e

if [ "$RC" -ne 0 ]; then
    log_error "build_policy.py failed (rc=$RC). First diagnostic lines:"
    grep -m 10 -E 'ERROR|error' "$BUILD_LOG" | sed 's/^/    /' >&2
    log_error "Full log: $BUILD_LOG"
    log_error "A 'unknown type X' error means a .te rule (most likely one of ours in"
    log_error "src/ohos_patches/) names a SELinux type that does not exist in OH policy."
    exit 1
fi
log_ok "build_policy.py finished"

# ---------------------------------------------------------------------------
# 4. Select the installable artifact (BUILD.gn:875-890).
# ---------------------------------------------------------------------------
if [ "$COMPONENTS" = "vendor" ]; then
    SRC_POLICY="$WORK/policy.31"
elif [ "$COMPONENTS" = "default" ] && [ "$DEV_MODE" = "false" ]; then
    SRC_POLICY="$WORK/developer/policy.31"
else
    SRC_POLICY="$WORK/policy.31"
fi
[ -f "$SRC_POLICY" ] || { log_error "expected artifact missing: $SRC_POLICY"; exit 1; }
log_info "Installable variant per BUILD.gn:884-887 -> ${SRC_POLICY#$WORK/}"

# 2026-11-09: the artifact is verified as a CANDIDATE and only copied to
# $OUT_POLICY after every check in section 5 passed.  Before, the copy came
# first, so a failed verification still left the unverified file in out/.
CAND="$VERIFY/policy.31.candidate"
cp "$SRC_POLICY" "$CAND"
NEW_MD5="$(md5sum "$CAND" | cut -d' ' -f1)"
NEW_SIZE="$(stat -c %s "$CAND")"
log_info "candidate policy.31 size=$NEW_SIZE md5=$NEW_MD5 (not yet in $OUT_POLICY)"

# ---------------------------------------------------------------------------
# 5. Offline verification.  policy.31 is boot-critical: a policy that loads but
#    is wrong bricks the device silently, so nothing here is optional.
# ---------------------------------------------------------------------------
VERIFY_FAIL=0

# 5-. The factory baseline is copied once into the private verify dir; every
#     later read (header, size, decompile, the gate's sha256) is of that copy,
#     so a baseline changing on disk mid-run cannot split the checks.
# No baseline at this point is final: FACTORY stays empty, so a baseline that
# appears later is never read and section 5d refuses for want of one.
FACTORY=""
if [ -f "$BASELINE" ]; then
    cp "$BASELINE" "$VERIFY/factory.31" || { log_error "cannot copy the factory baseline $BASELINE"; exit 1; }
    FACTORY="$VERIFY/factory.31"
    FACTORY_SHA=$(sha256sum "$FACTORY" | cut -d' ' -f1)
    log_info "factory baseline $BASELINE copied -> $FACTORY (sha256 $FACTORY_SHA)"
fi

# 5a. Binary header: magic + policy version must match the shipped baseline.
#     Layout (libsepol policydb_write): u32 magic, u32 len, char[len] "SE Linux",
#     u32 policyvers.  "SE Linux" is 8 bytes -> policyvers at offset 16.
hdr() { echo "magic=$(od -An -tx4 -j0  -N4 "$1" | tr -d ' ') vers=$(od -An -tu4 -j16 -N4 "$1" | tr -d ' ')"; }
NEW_HDR="$(hdr "$CAND")"
if [ -f "$FACTORY" ]; then
    OLD_HDR="$(hdr "$FACTORY")"
    OLD_SIZE="$(stat -c %s "$FACTORY")"
    OLD_MD5="$(md5sum "$FACTORY" | cut -d' ' -f1)"
    log_info "baseline: size=$OLD_SIZE md5=$OLD_MD5 $OLD_HDR"
    log_info "new     : size=$NEW_SIZE md5=$NEW_MD5 $NEW_HDR"
    if [ "$NEW_HDR" != "$OLD_HDR" ]; then
        log_error "header mismatch vs baseline — refusing (magic/policyvers must be identical)"
        VERIFY_FAIL=1
    else
        log_ok "header identical to baseline ($NEW_HDR)"
    fi
    DELTA=$(( NEW_SIZE - OLD_SIZE ))
    log_info "size delta vs baseline: $DELTA bytes"
    # A handful of extra allow rules is a few hundred bytes at most.  The
    # zygote-x property-area block also declares three new types, which widens
    # the per-attribute type ebitmaps policydb_write emits; measured 2026-08-05
    # the whole block (3 types + 6 allow rules + 1 type_transition + 3
    # associate rules) costs exactly +295 bytes over the shipped baseline.  The
    # ceiling stays at 8192: anything beyond that means the input file SET
    # changed, not just our .te block.
    if [ "$DELTA" -lt -1024 ] || [ "$DELTA" -gt 8192 ]; then
        log_error "size delta $DELTA is outside the plausible range for a few added rules"
        VERIFY_FAIL=1
    else
        log_ok "size delta plausible for the added rule set"
    fi
else
    log_warn "no baseline at $BASELINE — header/size cross-check skipped ($NEW_HDR)"
fi

# 5b. Rule presence.  checkpolicy decompiles a BINARY policy back to CIL
#     (-b read binary, -M MLS, -C emit CIL), which is the only way to assert on
#     what actually landed in the artifact rather than on the .te we fed in.
NEW_CIL="$VERIFY/new.cil"
"$TOOL_PATH/checkpolicy" -b -M -C -o "$NEW_CIL" "$CAND" > "$VERIFY/decompile.log" 2>&1 \
    || { log_error "checkpolicy could not read back $CAND — artifact is not a valid binary policy"; exit 1; }
log_ok "decompiled artifact -> $NEW_CIL ($(stat -c %s "$NEW_CIL") bytes)"

if [ -f "$FACTORY" ]; then
    # The factory CIL is the lost-rule gate's (5d) reference: a checkpolicy that
    # fails part-way can leave a prefix, and 5d would then compare only that
    # prefix.  A failed decompile removes it, so 5d refuses for want of a baseline.
    rm -f "$VERIFY/baseline.cil"
    if ! "$TOOL_PATH/checkpolicy" -b -M -C -o "$VERIFY/baseline.cil" "$FACTORY" \
            >> "$VERIFY/decompile.log" 2>&1; then
        log_error "checkpolicy could not read the factory baseline $BASELINE (see $VERIFY/decompile.log)"
        rm -f "$VERIFY/baseline.cil"
        VERIFY_FAIL=1
    fi
    if [ -f "$VERIFY/baseline.cil" ]; then
        diff <(grep ' appspawn ' "$VERIFY/baseline.cil" | sort) \
             <(grep ' appspawn ' "$NEW_CIL" | sort) \
             > "$VERIFY/appspawn.diff" || true
        log_info "appspawn rule diff vs baseline -> $VERIFY/appspawn.diff"
        sed -n '1,40p' "$VERIFY/appspawn.diff" | sed 's/^/    /'
    fi
fi

# The decompiler emits one merged rule per (source, target, class) key.
extract_perms() { sed -n "s/^(allow $2 $3 ($4 (\(.*\))))$/\1/p" "$1" | head -1; }
require_perms() {  # $1 label, $2 perms-string, $3.. required
    local label="$1" got="$2"; shift 2
    local miss=""
    for p in "$@"; do
        case " $got " in *" $p "*) ;; *) miss="$miss $p" ;; esac
    done
    if [ -z "$got" ]; then
        log_error "$label: rule ABSENT from the built policy"; VERIFY_FAIL=1; return
    fi
    if [ -n "$miss" ]; then
        log_error "$label: missing perms:$miss   (present: $got)"; VERIFY_FAIL=1; return
    fi
    log_ok "$label: present with all required perms ($got)"
}

# On /dev itself the domain must gain ONLY dir permissions (scheme B).  A
# dev_file:file rule here would mean the property area never got its own type
# and the whole of /dev is exposed -- that is scheme A, which was rejected.
# NOTE on `search`: the .te asks for it, but it never appears on this rule in
# the artifact.  OH already grants it to every domain --
# `(allow domain dev_file (dir (search)))` -- and build_policy_api.py:286 runs
# secilc with -O, which drops the now-redundant per-domain copy.  Asserting it
# on the appspawn rule would therefore fail on a CORRECT policy, so the two
# halves are checked separately: the perms only we add, then the inherited one.
require_perms "allow appspawn dev_file:dir" \
    "$(extract_perms "$NEW_CIL" appspawn dev_file dir)" \
    write add_name
if grep -q '^(allow domain dev_file (dir (.*search' "$NEW_CIL"; then
    log_ok "dev_file:dir search inherited from the domain-wide rule"
else
    log_error "no domain-wide 'allow domain dev_file:dir search' — appspawn cannot look up"
    log_error "__properties__ inside /dev; the rule must be added explicitly."
    VERIFY_FAIL=1
fi
require_perms "allow appspawn androidprop_file:dir" \
    "$(extract_perms "$NEW_CIL" appspawn androidprop_file dir)" \
    create getattr search write add_name remove_name
require_perms "allow appspawn androidprop_file:file" \
    "$(extract_perms "$NEW_CIL" appspawn androidprop_file file)" \
    create open read write getattr map relabelfrom unlink
require_perms "allow appspawn default_prop:file" \
    "$(extract_perms "$NEW_CIL" appspawn default_prop file)" \
    relabelto open read write getattr map unlink
require_perms "allow appspawn properties_serial:file" \
    "$(extract_perms "$NEW_CIL" appspawn properties_serial file)" \
    relabelto open read write getattr map unlink
require_perms "allow appspawn proc_cpuinfo_file:file" \
    "$(extract_perms "$NEW_CIL" appspawn proc_cpuinfo_file file)" \
    read open getattr

# 5c. Scheme-B structural assertions.
#     (i) the three new types must be DECLARED in the artifact;
#     (ii) the name-based type_transition must be present -- it is the only
#          mechanism that labels a RUNTIME-created /dev/__properties__, since
#          nothing on OH restorecons /dev and file_contexts therefore never
#          fires.  Without it the directory silently stays dev_file and every
#          rule above becomes dead weight;
#     (iii) appspawn must NOT hold any dev_file:file permission (scheme A).
for t in androidprop_file default_prop properties_serial; do
    if grep -q "(type $t)" "$NEW_CIL"; then
        log_ok "type $t declared in the built policy"
    else
        log_error "type $t MISSING from the built policy"
        VERIFY_FAIL=1
    fi
done

if grep -q '(typetransition appspawn dev_file dir "__properties__" androidprop_file)' "$NEW_CIL"; then
    log_ok "type_transition appspawn dev_file:dir -> androidprop_file (\"__properties__\") present"
else
    log_error "name-based type_transition for __properties__ MISSING — the area directory"
    log_error "would be created as dev_file and none of the androidprop_file rules would apply"
    VERIFY_FAIL=1
fi

DEVFILE_FILE_PERMS="$(extract_perms "$NEW_CIL" appspawn dev_file file)"
if [ -n "$DEVFILE_FILE_PERMS" ]; then
    log_error "appspawn holds dev_file:file ($DEVFILE_FILE_PERMS) — that is scheme A"
    log_error "(blanket access to every unlabelled node under /dev) and is rejected."
    VERIFY_FAIL=1
else
    log_ok "no appspawn dev_file:file rule — /dev exposure stays at dir level"
fi

# 5d. No factory rule may be lost (2026-11-09, R-OH-003).  The device boots on
#     the factory policy; every service there was tested against it.  Our
#     policy is built from a newer OH source than the device firmware, so a
#     rule the firmware's sources had can silently disappear (measured: 7
#     faultloggerd -> toybox_exec rules, now restored by zz_adapter_compat).
#     Both policies are decompiled and every allow-family rule is split into
#     one line per permission; attribute sets compare by member.  Any factory
#     line absent from the candidate fails the build.  Additions are listed by
#     source domain for review, never fail.  The comparison is
#     selinux_lost_rules.sh (POSIX awk; a gate that cannot decide fails -- the
#     inline gawk-only splitter passed vacuously under mawk until 2026-11-24).
#     The 8 lines the ECS-only selinux_adapter revision gave the factory policy
#     are listed, exact, in selinux_lost_rules.known (sha pinned in the helper);
#     only a lost line outside that list fails.
if [ -f "$FACTORY" ] && [ -f "$VERIFY/baseline.cil" ]; then
    # selinux_lost_rules.sh: 0 = none lost, 1 = lost; anything else (2 undecidable,
    # 127 helper missing, ...) fails too.
    set +e
    bash "$SCRIPT_DIR/selinux_lost_rules.sh" "$VERIFY/baseline.cil" "$NEW_CIL" "$VERIFY" "$FACTORY"
    GATE_RC=$?
    set -e
    if [ "$GATE_RC" -ne 0 ] && [ "$GATE_RC" -ne 1 ]; then
        log_error "lost-rule gate could not decide (rc=$GATE_RC, see the message above) — treated as a failure"
        VERIFY_FAIL=1
    fi
    LOST=$(wc -l < "$VERIFY/lost_factory.txt" 2>/dev/null || echo "?")
    ADDED=$(wc -l < "$VERIFY/added.txt" 2>/dev/null || echo "?")
    log_info "vs factory: $(wc -l < "$VERIFY/baseline.lines" 2>/dev/null || echo "?") factory lines, $ADDED added, $LOST lost"
    if [ "$GATE_RC" -eq 1 ]; then
        log_error "$(wc -l < "$VERIFY/lost_unexplained.txt" 2>/dev/null || echo "?") factory policy line(s) are missing from the new policy and not known gaps -> $VERIFY/lost_unexplained.txt"
        sed -n '1,20p' "$VERIFY/lost_unexplained.txt" | sed 's/^/    /' >&2
        VERIFY_FAIL=1
    elif [ "$GATE_RC" -eq 0 ] && [ -s "$VERIFY/lost_known.txt" ]; then
        log_warn "$LOST factory line(s) lost, all known gaps (selinux_lost_rules.known) -> $VERIFY/lost_known.txt"
    elif [ "$GATE_RC" -eq 0 ]; then
        log_ok "no factory rule lost (new policy is a superset of the factory policy)"
    fi
    if [ -f "$VERIFY/added.txt" ]; then
        log_info "added lines by source (review list, $VERIFY/added.txt):"
        awk '$1 ~ /^\(allow/ {print $2}' "$VERIFY/added.txt" | sort | uniq -c | sort -rn | sed 's/^/    /'
    fi
else
    log_error "no factory baseline (SELINUX_POLICY_BASELINE) — the lost-rule gate cannot run; refusing"
    VERIFY_FAIL=1
fi

# Outcome, machine-readable next to the candidate ($CAND.status, one line):
#   PUBLISHED      the candidate is now $OUT_POLICY
#   NOT_PUBLISHED  it passed only because every lost line is a known gap; rc 0,
#                  $OUT_POLICY unchanged
#   FAILED         verification failed; rc 1, $OUT_POLICY unchanged
# A caller that needs a new policy.31 must read the status, not only rc.
cand_status() {  # $1 = outcome, rest = key=value fields
    local o="$1"; shift
    printf '%s %s cand_sha=%s\n' "$o" "$*" "$(sha256sum "$CAND" 2>/dev/null | cut -d' ' -f1)" > "$CAND.status"
}

if [ "$VERIFY_FAIL" -ne 0 ]; then
    cand_status FAILED "out=$OUT_POLICY"
    log_error "compile_selinux_policy: verification FAILED — $OUT_POLICY left unchanged; candidate kept at $CAND"
    exit 1
fi

# The gate's known-gap split must be there to read: missing or unreadable is
# undecidable, never "no known losses".
if [ ! -f "$VERIFY/lost_known.txt" ] || [ ! -r "$VERIFY/lost_known.txt" ]; then
    cand_status FAILED "reason=lost_known_unreadable out=$OUT_POLICY"
    log_error "compile_selinux_policy: $VERIFY/lost_known.txt missing or unreadable — undecidable, $OUT_POLICY left unchanged"
    exit 1
fi

# A candidate that passed only because its losses are known gaps lacks rules
# the boards' policy has: it is not published (out/ keeps the tracked policy,
# which a later build would otherwise take as its reference).
if [ -s "$VERIFY/lost_known.txt" ]; then
    KNOWN_N=$(wc -l < "$VERIFY/lost_known.txt" | tr -d ' ')
    cand_status NOT_PUBLISHED "known_gaps=$KNOWN_N factory=$FACTORY_SHA out=$OUT_POLICY"
    log_warn "compile_selinux_policy: candidate NOT published — it lacks $KNOWN_N factory line(s) of selinux_lost_rules.known; candidate kept at $CAND (status $CAND.status)"
    log_warn "POLICY NOT PUBLISHED (known gaps only): $OUT_POLICY unchanged"
    exit 0
fi

cp "$CAND" "$OUT_POLICY"
cand_status PUBLISHED "out=$OUT_POLICY"
log_ok "compile_selinux_policy complete: $OUT_POLICY (size=$NEW_SIZE md5=$NEW_MD5)"
log_warn "NOT deployed. policy.31 is boot-critical — follow deploy/DEPLOY_SOP.md"
log_warn "(load it at runtime via /sys/fs/selinux/load and survive a reboot before"
log_warn " it is ever written into /system)."
