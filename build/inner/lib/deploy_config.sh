#!/bin/bash
# Host snapshot and shared source selection for both deployment entry points.
# Never fails: it runs in EXIT traps under errexit, where a failing rm would end the trap before zset_restore puts an
# armed zygote set back, or turn a finished deployment into a failure (#227 review r227f).  A leftover dir is a WARN.
config_snapshot_cleanup() {
    if [ -n "${CONFIG_SNAPSHOT:-}" ]; then
        rm -rf -- "$CONFIG_SNAPSHOT" || echo "WARN: config snapshot cleanup failed: $CONFIG_SNAPSHOT left behind" >&2
    fi
}

config_snapshot_prepare() {
    local i rel rc mapped
    local helper="$SCRIPT_DIR/../build/inner/lib/deploy_config.py"
    local paths=() indices=()
    CONFIG_SNAPSHOT=
    [ "$M_N" -gt 0 ] || return 0
    mapped=$(python3 -B "$helper" classify "$ADAPTER_ROOT" -- "${M_SRC[@]}") || return
    i=0
    while IFS= read -r rel; do
        if [ "$rel" != "-" ]; then M_SRC[$i]="$rel"; fi
        i=$((i + 1))
    done <<< "$mapped"

    for ((i = 0; i < M_N; i++)); do
        case "${M_SRC[$i]}" in out/config/*) ;; *) continue ;; esac
        case "$1" in
            selected) [ "${SEL[$i]}" = 1 ] || continue ;;
            boot) [ "${M_GROUP[$i]}" = boot_image ] || continue ;;
            P2|P3)
                case "${M_KEY[$i]}" in policy.31|file_contexts) ;; *) continue ;; esac ;;
            P5|P6)
                [ "${M_GROUP[$i]}" = oh_service ] || [ "${M_KEY[$i]}" = system-sandbox.json ] || continue ;;
            # zygote.cfg: a B′ manifest (an app_process64 row) deploys it in P8 with the zygote binaries
            # (pair_zygote), a pre-B′ one in P14 -- the phase that deploys it pins it (#227 review: P8 wrote the
            # set, then failed on an unpinned zygote.cfg)
            P8)
                case "${M_KEY[$i]}" in linker64|dex2oat64|profman|dexoptanalyzer|crash_dump64|zygote) ;;
                    zygote.cfg) [ -n "${M_IDX[app_process64]-}" ] || continue ;;
                    *) continue ;; esac ;;
            P9) case "${M_GROUP[$i]}" in bionic|aosp_lib_*) ;; *) continue ;; esac ;;
            P10) case "${M_GROUP[$i]}" in oh_kit|mali) ;; *) continue ;; esac ;;
            P11) case "${M_GROUP[$i]}" in framework_jar|webview) ;; *) continue ;; esac ;;
            P12) [ "${M_GROUP[$i]}" = boot_image ] || continue ;;
            P13) case "${M_GROUP[$i]}" in android_etc|tz|cacerts|fonts) ;; *) continue ;; esac ;;
            P14) case "${M_KEY[$i]}" in ld.config.txt) ;;
                    zygote.cfg) [ -z "${M_IDX[app_process64]-}" ] || continue ;;
                    *) continue ;; esac ;;
            P0|P15) ;;
            *) continue ;;
        esac
        paths+=("${M_SRC[$i]}")
        indices+=("$i")
    done
    [ "${#paths[@]}" -gt 0 ] || return 0
    CONFIG_SNAPSHOT=$(mktemp -d "${TMPDIR:-/tmp}/deploy-config.XXXXXXXX") || return
    trap config_snapshot_cleanup EXIT
    if mapped=$(python3 -B "$helper" snapshot "$ADAPTER_ROOT" "$CONFIG_SNAPSHOT" "${paths[@]}"); then
        i=0
        while IFS= read -r rel; do
            M_SRC[${indices[$i]}]="out/config/$rel"
            i=$((i + 1))
        done <<< "$mapped"
    else
        rc=$?
        echo "ERROR: config snapshot failed (rc=$rc). Publish or pull deploy-config before deploying." >&2
        return "$rc"
    fi
}

row_src() {
    local rel="${M_SRC[$1]}"
    case "$rel" in
        out/config/*)
            local pinned="${CONFIG_SNAPSHOT:-}/${rel#out/config/}"
            if [ -z "${CONFIG_SNAPSHOT:-}" ] || [ ! -f "$pinned" ]; then
                echo "ERROR: config source has no verified snapshot: $rel" >&2
                return 3
            fi
            printf '%s\n' "$pinned"
            ;;
        *) printf '%s/%s\n' "$ADAPTER_ROOT" "$rel" ;;
    esac
}
