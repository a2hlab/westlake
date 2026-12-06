# FROZEN: deploy/deploy_update.sh at main 86ffcbae, the per-row functions verbatim (T195).  Do not edit: the T195
# parity test runs these (one hdc call per step) beside deploy/row_push.sh on the same fake board and
# requires the same error text and the same device end state for every failure path.
run() {
    if [ $DRY_RUN -eq 1 ]; then
        echo "  [DRY] $*"
    else
        MSYS_NO_PATHCONV=1 "$@" || { echo "  FAIL: $*"; return 1; }
    fi
}

hdc_sh() {
    hdc_t shell "$@" 2>&1 | tr -d '\r'
}

dev_md5() {
    hdc_sh "md5sum $1 2>/dev/null" | awk '{print $1}' | head -1
}

push_file() {
    local local_path="$1"
    local device_path="$2"
    [ -f "$local_path" ] || { echo "  FAIL: source missing: $local_path" >&2; return 1; }
    local win_path=$(to_win "$local_path")
    if [ $DRY_RUN -eq 1 ]; then
        echo "  [DRY] hdc -t $HDC_SERIAL file send $win_path $device_path"
    else
        local out
        out=$(hdc_t file send "$win_path" "$device_path" 2>&1)
        if echo "$out" | grep -qi 'fail\|error'; then
            echo "  FAIL: $(basename $local_path) — $out"
            return 1
        else
            echo "  $(basename $local_path) → $device_path"
        fi
    fi
}

stage_push_new() {
    local local_path="$1" newp="$2" bn want got
    bn=$(basename "$local_path")
    if [ $DRY_RUN -eq 1 ]; then
        echo "  [DRY] stage $local_path -> $STAGE_DIR/$bn -> $newp"
        return 0
    fi
    want=$(md5sum "$local_path" | cut -d' ' -f1)
    hdc_t shell "mkdir -p $STAGE_DIR" >/dev/null 2>&1 || true
    push_file "$local_path" "$STAGE_DIR/$bn" || return 1
    got=$(dev_md5 "$STAGE_DIR/$bn")
    [ "$got" = "$want" ] || { echo "  FAIL: $bn staged md5 ${got:-absent} != local $want" >&2; return 1; }
    hdc_t shell "cp $STAGE_DIR/$bn $newp && rm -f $STAGE_DIR/$bn" >/dev/null 2>&1 || true
    got=$(dev_md5 "$newp")
    [ "$got" = "$want" ] || { echo "  FAIL: $bn md5 at $newp ${got:-absent} != local $want" >&2; return 1; }
}

finalize_row() {
    local i=$1 dst="${M_DST[$1]}" label="${M_LABEL[$1]}" ctx="" got want
    local newp="$dst.new"
    run hdc_t shell chmod "${M_MODE[$i]}" "$newp" || die "${M_KEY[$i]}: chmod failed"
    if [ "$label" != "-" ]; then
        ctx="u:object_r:$label:s0"
    else
        case "$dst" in
            /system/android/lib64/*) ctx="" ;;   # restorecon after the rename
            *)  # keep the label the replaced file had (an OH factory file keeps its own)
                if [ $DRY_RUN -eq 0 ]; then
                    ctx=$(hdc_sh "ls -Z $dst 2>/dev/null" | awk '{print $1}' | grep ':' | head -1 || true)
                fi ;;
        esac
    fi
    if [ -n "$ctx" ]; then
        run hdc_t shell chcon "$ctx" "$newp" || die "${M_KEY[$i]}: chcon $ctx failed"
    fi
    if has_flag $i boot_critical; then
        # keep the previous version once per deploy (feedback_bootcritical_deploy_safety).  A row already holding these
        # bytes (an unchanged member of a pair deployed whole) keeps its .bak as it is: refreshing it would overwrite
        # the last known good copy with the same bytes (#245 final review item 4).
        if [ $DRY_RUN -eq 0 ] && [ "$(dev_md5 "$dst")" = "$(md5sum "$(row_src $i)" | awk '{print $1}')" ]; then
            echo "    ${M_KEY[$i]}: these bytes are already on the board -- its .bak is left as it is"
        else
            run hdc_t shell "if [ -f $dst ]; then cp -a $dst $dst.bak; fi" || die "${M_KEY[$i]}: .bak failed"
        fi
    fi
    run hdc_t shell mv -f "$newp" "$dst" || die "${M_KEY[$i]}: rename onto $dst failed"
    if [ "$label" = "-" ]; then
        case "$dst" in /system/android/lib64/*) run hdc_t shell restorecon "$dst" || die "${M_KEY[$i]}: restorecon failed" ;; esac
    fi
    [ $DRY_RUN -eq 1 ] && return 0
    want=$(md5sum "$(row_src $i)" | awk '{print $1}')
    got=$(dev_md5 "$dst")
    [ "$want" = "$got" ] || die "${M_KEY[$i]} md5 mismatch after rename (local=$want device=${got:-absent})"
    if [ -n "$ctx" ]; then
        got=$(hdc_sh "ls -Z $dst 2>/dev/null" | awk '{print $1}' | head -1)
        if [ "$got" != "$ctx" ]; then
            if has_flag $i after_policy; then
                die "${M_KEY[$i]}: label is '${got:-?}', want $ctx — the type exists only in OUR policy.31; deploy policy.31 first (P2)"
            fi
            die "${M_KEY[$i]}: label is '${got:-?}', want $ctx"
        fi
    fi
    echo "    ok ${M_KEY[$i]}  md5 $want${ctx:+  $ctx}"
}

deploy_row() {
    local i=$1
    [ "${SEL[$i]}" = "1" ] || return 0
    [ "${DONE[$i]}" = "1" ] && return 0
    if has_flag $i chunked; then
        push_file_chunked "$(row_src $i)" "${M_DST[$i]}.new" || exit 1
    else
        stage_push_new "$(row_src $i)" "${M_DST[$i]}.new" || exit 1
    fi
    finalize_row $i
    DONE[$i]=1
}

