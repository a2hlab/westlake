#!/bin/bash
# ============================================================================
# compile_oh_kit_appsec.sh — zygote-x child-specialization small items: liboh_kit_appsec.so
# (Direction 2 / Bionic. Template: compile_oh_kit_begetutil.sh / shim_env.sh.)
#
# Contents: the two OH capabilities an Android fork child needs in order to
# become a normal OH application process, ported from OH source because a
# Bionic process cannot load the musl .z.so originals (design 1.2.1):
#
#   1. HapContext::HapDomainSetcontext (hap_restorecon.cpp) — reads
#      /system/etc/selinux/targeted/contexts/sehap_contexts, resolves
#      apl+package+flags to the target SELinux domain (apl=normal ->
#      normal_hap) and setcon()s into it.  Replaces AOSP's
#      selinux_android_setcontext, which resolves against Android's
#      seapp_contexts and cannot work here (zygote_x_design_v3).
#   2. SetSelfTokenID (token_setproc.c) — writes the OH access_token id into
#      the kernel via /dev/access_token_id ioctl.  Must run while still uid 0
#      (zygote_x_design_v3 ordering rule).
#
# Trimmed deliberately (measured, not assumed — see debug report P2-12):
#   - MCS_ENABLE not defined: device haps run at plain :s0 with no categories
#     (ps -efZ on DAYU200), so the MCS level machinery changes nothing here.
#   (restore_task.cpp and seharmony_hisysevent_adapter.cpp ARE compiled: the
#    file-restore half of hap_restorecon.cpp references RestoreTask::*,
#    WriteRefreshInfo and ReportSeharmonyHapFileRestoreFinish, so dropping them
#    only moved the failure to link time.  Neither drags cJSON in, and the
#    hisysevent adapter built without -DHAS_HISYSEVENT_PART is OH's own
#    no-reporting variant.)
#
# libselinux comes from AOSP (external/selinux, Bionic-built, already deployed
# as /system/android/lib/libselinux.so).  The kernel SELinux interface is the
# same on both systems, so the AOSP build is used directly rather than porting
# a second copy; the five context-API symbols the OH code needs are exported
# by src/aosp_patches/external/selinux/libselinux/exported.map.txt.patch.
#
# Source:   src/framework/oh-kit/appsec/{pristine,patches,origin.txt}
# Output:   out/oh-kit/liboh_kit_appsec.so
# Run location: Linux x86_64 cross-compile host (requires OH_ROOT and AOSP_ROOT) (invoked via build/build_oh_kit.sh).
# ============================================================================
set -e

if [ "$BUILD_INNER_INVOKED" != "1" ]; then
    echo "ERROR: helper script - invoke via build/build_oh_kit.sh" >&2
    exit 2
fi

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
source "$SCRIPT_DIR/../../config.sh"
source "$SCRIPT_DIR/shim_env.sh"

MOD_DIR="$ADAPTER_ROOT/src/framework/oh-kit/appsec"
STAGING="$SHIM_OUT/src-appsec"
OBJDIR="$SHIM_OUT/obj-appsec"
OUT_SO="$SHIM_OUT/liboh_kit_appsec.so"
SONAME="liboh_kit_appsec.so"

for arg in "$@"; do
    case "$arg" in
        --clean) rm -rf "$STAGING" "$OBJDIR" ;;
    esac
done
mkdir -p "$SHIM_OUT" "$OBJDIR"

# securec (memcpy_s family) from liboh_kit_utils.so.  Logging deliberately does
# NOT go through liboh_kit_hilog: that is a second, independent hilogd client
# with its own socket, and a second write end breaks the zygote fork fd audit
# (see bridge/oh_hilog_to_liblog.c for the full account).  HiLogPrint is served
# by that bridge on top of the impersonating liblog instead.
[ -f "$SHIM_OUT/liboh_kit_utils.so" ] || { log_error "liboh_kit_utils.so missing — build cutils first"; exit 1; }
# 2026-11-04: libselinux lives in the base group (built BEFORE oh-kit), see
# GROUP_BASE in build/build_aosp_lib.sh.
AOSP_SELINUX="$ADAPTER_ROOT/out/aosp_lib/base/libselinux.so"
[ -f "$AOSP_SELINUX" ] || { log_error "libselinux.so missing — build_aosp_lib.sh --group=base first"; exit 1; }
# The impersonating liblog (its backend speaks the hilogd socket protocol), which
# the HiLogPrint bridge forwards to.  It lives in the core group, not bionic.
[ -f "$ADAPTER_ROOT/out/aosp_lib/core/liblog.so" ] || { log_error "liblog.so missing — build_aosp_lib.sh --group=core --modules=liblog first"; exit 1; }

shim_stage_module "$MOD_DIR" "$STAGING"

SELA="$STAGING/base/security/selinux_adapter"
TOKEN="$STAGING/base/security/access_token/interfaces/innerkits/token_setproc"
AOSP_SELINUX_DIR="$SHIM_AOSP/external/selinux/libselinux"

SRCS=(
    "$SELA/framework/policycoreutils/src/hap_restorecon.cpp"
    "$SELA/framework/policycoreutils/src/sehap_contexts_trie.cpp"
    "$SELA/framework/policycoreutils/src/selinux_error.cpp"
    "$SELA/framework/policycoreutils/src/selinux_log.c"
    # Link-time requirements of hap_restorecon.cpp's file-restore half
    # (RestoreTask::*, WriteRefreshInfo, ReportSeharmonyHapFileRestoreFinish).
    # hisysevent_adapter without -DHAS_HISYSEVENT_PART is OH's own no-reporting
    # variant, not a stub of ours; restore_task.cpp pulls no cJSON.
    "$SELA/framework/policycoreutils/src/restore_task.cpp"
    "$SELA/framework/policycoreutils/src/seharmony_hisysevent_adapter.cpp"
    # Read/Write/DeleteRefreshInfo (the file-restore resume bookkeeping) live
    # here, not behind MCS_ENABLE as first assumed — so the real cJSON library
    # comes with them.  cJSON.c is self-contained C over libc; the dependency
    # chain terminates here.
    "$SELA/framework/policycoreutils/src/seharmony_cjson.cpp"
    "$STAGING/third_party/cJSON/cJSON.c"
    "$TOKEN/src/token_setproc.c"
    # HiLogPrint -> __android_log_write, so the OH sources above log through the
    # process's single (impersonated) liblog write end.
    "$MOD_DIR/bridge/oh_hilog_to_liblog.c"
)

MOD_INC=(
    -I"$SELA/interfaces/policycoreutils/include"
    -I"$SELA/framework/policycoreutils/include"
    -I"$TOKEN/include"
    # AOSP libselinux: public headers plus the source root, because the OH code
    # includes the library-internal "src/callbacks.h" by that exact path.
    -I"$AOSP_SELINUX_DIR/include"
    -I"$AOSP_SELINUX_DIR"
    # cJSON header only: seharmony_cjson.h (reached via restore_task.h) needs
    # the CJson typedef.  No cJSON TU is compiled — every consumer of it is
    # MCS_ENABLE-guarded and this port does not define that.
    -I"$STAGING/third_party/cJSON"
    # securec headers, same source the other shims use
    -I"$ADAPTER_ROOT/src/framework/oh-kit/cutils/pristine/third_party/bounds_checking_function/include"
    # OH hilog HEADERS only (HiLogPrint declaration for selinux_log.c).  Headers
    # are harmless; it is LINKING liboh_kit_hilog that would add a second hilogd
    # socket, and that is what bridge/oh_hilog_to_liblog.c exists to avoid.
    -I"$ADAPTER_ROOT/src/framework/oh-kit/hilog/pristine/base/hiviewdfx/hilog/interfaces/native/innerkits/include"
    # AOSP liblog headers for that bridge (android/log.h)
    -I"$SHIM_AOSP/system/logging/liblog/include"
)

# _GNU_SOURCE for the GNU string/regex surface the OH code assumes.
# NOT defined: MCS_ENABLE (see header comment), SELINUX_TEST, HAS_HISYSEVENT_PART.
MOD_DEFS=(-D_GNU_SOURCE)

# MOD_INC goes FIRST, ahead of the base flags.  Every other shim appends its
# includes, but this module must beat src/framework/oh-kit/common/include, which
# carries a deliberately minimal selinux/selinux.h (getcon/freecon only, for
# the other shims).  With the usual ordering that stub wins the lookup and the
# real libselinux header is never read, so security_class_t and everything
# else libselinux declares comes up undefined (measured 2026-08-06).
HAP_CFLAGS=(   "${MOD_INC[@]}" "${SHIM_CFLAGS_BASE[@]}"   "${MOD_DEFS[@]}" )
HAP_CXXFLAGS=( "${MOD_INC[@]}" "${SHIM_CXXFLAGS_BASE[@]}" "${MOD_DEFS[@]}" )

for s in "${SRCS[@]}"; do
    case "$s" in
        *.cpp) shim_compile_one "$s" "$OBJDIR" HAP_CXXFLAGS ;;
        *)     shim_compile_one "$s" "$OBJDIR" HAP_CFLAGS ;;
    esac
done

link_args=(-loh_kit_utils -L"$(dirname "$AOSP_SELINUX")" -lselinux -L"$ADAPTER_ROOT/out/aosp_lib/core" -llog)
# Measure mode (alone or with record): shim_link_so links nothing and records nothing, so there is no link record to
# check and no fresh library; the gates below read the existing $OUT_SO in place (#222 review r3, B).
if [ -n "${SHIM_RECORD:-}" ] && [ "${SHIM_MEASURE:-0}" != "1" ]; then
    record_offset=$(wc -c < "$SHIM_RECORD")
    shim_link_so "$SONAME" "$OUT_SO" "$OBJDIR" "${link_args[@]}"
    expected_record=$(IFS=$'\x1f'; printf 'L\t%s\t%s\t%s' "$SONAME" "$OBJDIR" "${link_args[*]}")
    actual_record=$(tail -c "+$((record_offset + 1))" "$SHIM_RECORD")
    record_end=$(wc -c < "$SHIM_RECORD")
    if [ "$actual_record" != "$expected_record" ] ||
        [ "$((record_end - record_offset))" -ne "$(LC_ALL=C printf '%s\n' "$expected_record" | wc -c)" ]; then
        log_error "Missing or inconsistent link record for $SONAME"
        exit 1
    fi
    exit 0
fi

if [ "${SHIM_MEASURE:-0}" = "1" ]; then
    shim_link_so "$SONAME" "$OUT_SO" "$OBJDIR" "${link_args[@]}"
    linked_so="$OUT_SO"
else
    link_dir=$(mktemp -d "$SHIM_OUT/.appsec-link.XXXXXX")
    trap 'rm -rf -- "$link_dir"' EXIT
    linked_so="$link_dir/$SONAME"
    shim_link_so "$SONAME" "$linked_so" "$OBJDIR" "${link_args[@]}"
fi
shim_check_closure "$linked_so"

# Entry-point gate: a link that silently dropped the two functions this whole
# library exists for would still "succeed" (apk_installer lesson, bionic_app_fwk_build_debug_report PI-1).
symbols=$("$SHIM_READELF" --dyn-syms -W "$linked_so")
# HapContext::HapDomainSetcontext(HapDomainInfo&) has C++ linkage.
for sym in _ZN10HapContext19HapDomainSetcontextER13HapDomainInfo SetSelfTokenID; do
    awk -v sym="$sym" '
        $4 == "FUNC" && ($5 == "GLOBAL" || $5 == "WEAK") &&
        ($6 == "DEFAULT" || $6 == "PROTECTED") && $7 ~ /^[0-9]+$/ {
            name = $8
            sub(/@@[^@]+$/, "", name)
            if (name == sym) found = 1
        }
        END { exit !found }
    ' <<< "$symbols" || { log_error "entry symbol missing from $SONAME: $sym"; exit 1; }
done

out_size=$(stat -c%s "$linked_so") || { log_error "Could not stat $OUT_SO"; exit 1; }
out_md5=$(md5sum "$linked_so") || { log_error "Could not hash $OUT_SO"; exit 1; }
if [ -d "$OUT_SO" ]; then
    log_error "Expected a library file path, found a directory: $OUT_SO"
    exit 1
fi
[ "$linked_so" = "$OUT_SO" ] || mv -f -- "$linked_so" "$OUT_SO"   # measure mode checked it in place
log_ok "liboh_kit_appsec.so: $out_size bytes, md5 ${out_md5%% *}"
