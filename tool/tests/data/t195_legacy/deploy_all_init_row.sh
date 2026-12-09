# FROZEN: deploy/deploy_all_init.sh at main 86ffcbae, the per-row functions verbatim (T195).  Do not edit: the T195
# parity test runs these (one hdc call per step) beside deploy/row_push.sh on the same fake board and
# requires the same error text and the same device end state for every failure path.
chomp() { tr -d '\r\n'; }

# dev_w "<cmd>" — device WRITE.  Dry-run prints it instead.
dev_w() {
    if [ "$DRY_RUN" = "1" ]; then
        # fd 9 = the script's original stdout (opened below): callers discard
        # the command's own stdout/stderr, the dry-run line must survive that.
        echo "  [DRY] $HDC -t $HDC_SERIAL shell $*" >&9
    else
        hdc_t shell "$@"
    fi
}

dev_w() {
    if [ "$DRY_RUN" = "1" ]; then
        # fd 9 = the script's original stdout (opened below): callers discard
        # the command's own stdout/stderr, the dry-run line must survive that.
        echo "  [DRY] $HDC -t $HDC_SERIAL shell $*" >&9
    else
        hdc_t shell "$@"
    fi
}

dev_r() {
    if [ "$DRY_RUN" = "1" ]; then
        return 0
    fi
    hdc_t shell "$@" 2>/dev/null | tr -d '\r'
}

stage_push() {
    local local_path="$1"
    local device_path="$2"
    [ -f "$local_path" ] || abort "local missing: $local_path"
    local bn
    bn=$(basename "$local_path")
    if [ "$DRY_RUN" = "1" ]; then
        echo "  [DRY] stage_push $local_path -> $device_path"
        return 0
    fi
    local win
    win=$(to_win "$local_path")

    hdc_t file send "$win" "$STAGE_DIR/$bn" >/dev/null \
        || abort "hdc file send failed: $bn"

    local kind
    kind=$(dev_r "stat -c '%F' $STAGE_DIR/$bn 2>&1" | chomp)
    [ "$kind" = "regular file" ] \
        || abort "hdc quirk: $bn landed as '$kind' in staging (expected regular file)"

    local local_md5 stage_md5 final_md5
    local_md5=$(md5sum "$local_path" | awk '{print $1}')
    stage_md5=$(dev_r "md5sum $STAGE_DIR/$bn 2>/dev/null" | awk '{print $1}' | chomp)
    [ "$local_md5" = "$stage_md5" ] \
        || abort "md5 mismatch staging: $bn (local=$local_md5 stage=$stage_md5)"

    hdc_t shell "cp $STAGE_DIR/$bn $device_path && rm -f $STAGE_DIR/$bn" >/dev/null \
        || abort "cp failed: $STAGE_DIR/$bn → $device_path"

    final_md5=$(dev_r "md5sum $device_path 2>/dev/null" | awk '{print $1}' | chomp)
    [ "$local_md5" = "$final_md5" ] \
        || abort "md5 mismatch final: $bn (local=$local_md5 device=$final_md5)"

    ok "$bn → $device_path"
}

deploy_row() {
    local i=$1 src dst newp ctx="" label lbl want got
    src=$(row_src "$i"); dst="${M_DST[$i]}"; newp="$dst.new"; label="${M_LABEL[$i]}"
    if has_flag "$i" chunked; then
        stage_push_chunked "$src" "$newp"
    else
        stage_push "$src" "$newp"
    fi
    dev_w "chmod ${M_MODE[$i]} $newp" >/dev/null || abort "${M_KEY[$i]}: chmod failed"
    if [ "$label" != "-" ]; then
        ctx="u:object_r:$label:s0"
    else
        case "$dst" in
            /system/android/lib64/*) ctx="" ;;
            *) [ "$DRY_RUN" = "1" ] || ctx=$(dev_r "ls -Z $dst 2>/dev/null" | awk '{print $1}' | grep ':' | head -1 || true) ;;
        esac
    fi
    if [ -n "$ctx" ]; then
        dev_w "chcon $ctx $newp" >/dev/null 2>&1 || abort "${M_KEY[$i]}: chcon $ctx failed"
    fi
    if has_flag "$i" boot_critical; then
        dev_w "if [ -f $dst ]; then cp -a $dst $dst.bak; fi" >/dev/null || abort "${M_KEY[$i]}: .bak failed"
    fi
    dev_w "mv -f $newp $dst" >/dev/null || abort "${M_KEY[$i]}: rename onto $dst failed"
    if [ "$label" = "-" ]; then
        case "$dst" in /system/android/lib64/*) dev_w "restorecon $dst" >/dev/null 2>&1 || abort "${M_KEY[$i]}: restorecon failed" ;; esac
    fi
    [ "$DRY_RUN" = "1" ] && return 0
    want=$(md5sum "$src" | awk '{print $1}')
    got=$(dev_r "md5sum $dst 2>/dev/null" | awk '{print $1}' | chomp)
    [ "$want" = "$got" ] || abort "${M_KEY[$i]}: md5 after rename ${got:-absent} != local $want"
    if [ -n "$ctx" ]; then
        lbl=$(dev_r "ls -Z $dst" | awk '{print $1}' | head -1)
        [ "$lbl" = "$ctx" ] || abort "${M_KEY[$i]}: label not applied (want $ctx, got ${lbl:-<empty>})$(has_flag "$i" after_policy && echo ' — type only exists in OUR policy.31: P2 first')"
    fi
}

