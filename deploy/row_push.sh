# row_push.sh -- one manifest row onto the board in ONE device call after the transfer (T195, 2026-11-27).
# Sourced by deploy_all_init.sh and deploy_update.sh (deploy_row); not run on its own.
#
# Until T195 each row cost about eleven `hdc shell` round trips (stat, staged md5, cp, .new md5, chmod, the old label,
# chcon, .bak, mv, restorecon, final md5, label), ~1 s each: 11-13 s per file, a fresh-board install of the 611-row
# r12.3 manifest over 2 h.  Now: `hdc file send` to the stage path (chunked rows: their own verified transfer to
# <dst>.new), then one `hdc shell` running the same steps in the same order, each printing a marker, the reply ending
# in `__ROW_END__ <nonce>`.  A step that fails stops the device script there (the end marker follows its marker), and
# the host reports the step that failed, as before.  The host reads the reply strictly: every marker the device
# script prints on that path, once, in order, the end marker with this call's nonce as the last line, nothing else --
# hdc's stdout is the reply and its stderr goes to a file of its own that must stay empty (a byte there could
# otherwise end or split a reply line), the reply must end in exactly one newline after the end marker (a cut or
# trailing line is caught), hold no NUL byte (bash's read would drop it and the rest of its line, a CR behind it
# included), and a CR is accepted only as every line's CRLF (hdc on Windows): any other CR is a malformed reply
# (#295 Codex r1, r2).
#
# Steps (rp_device_script), each only after the ones before succeeded:
#   LINKS=          0, or the first path that must stop the row (K21, 2026-11-28; rp_links_sh): <dst>, <dst>.new,
#                   <dst>.bak when the row keeps one, and (stage rows) the staged file -- none a directory, none a
#                   symlink, nor any of their parent dirs up to /: a link would redirect the cp, the .bak or the
#                   rename into its referent, a directory would take them into an unchecked child; nothing is written.
#                   K25's link RP_CA_LINK passes only when it links to exactly RP_CA_DIR (whose parents are walked).
#   KIND=           stat -c %F of the staged file, which must be "regular file" (hdc quirk guard)     [stage rows]
#   STAGE_MD5=      md5 of the staged file == the local md5                                            [stage rows]
#   CP_RC=          cp stage <dst>.new && rm -f stage; non-zero stops the board script there (both
#                   scripts; #295 Codex r1: a cp or cleanup failure is never "fine because the md5 is")  [stage rows]
#   NEW_MD5=        md5 of <dst>.new == the local md5                                                  [stage rows]
#   CHMOD_RC=       chmod <mode> <dst>.new
#   OLDCTX=         label "-" outside /system/android/lib64: the replaced file's label (first field of ls -Z,
#                   kept only if it holds a ':'), applied below; empty: no chcon, no label read back
#   CHCON_RC=       chcon <ctx> <dst>.new                                              [when there is a ctx]
#   DST_MD5_BEFORE= / BAK=KEPT   .bak policy "changed" (deploy_update, #245 item 4): the board already holds these
#                   bytes -> the .bak is left as it is                                          [boot_critical]
#   BAK_RC=         if [ -f <dst> ]; then cp -a <dst> <dst>.bak; fi                             [boot_critical]
#   MV_RC=          mv -f <dst>.new <dst>
#   RESTORECON_RC=  restorecon <dst>                                     [label "-" under /system/android/lib64]
#   DST_KIND=       file when <dst> is a regular file and not a symlink after the rename (K21), else other
#   DST_MD5=        md5 of <dst> (read back)
#   DST_MODE=       stat -c %a of <dst> (read back; T195 adds it), == the manifest mode
#   DST_LABEL=      first field of ls -Z <dst> (read back), == the ctx                     [when there is a ctx]
# Every command's stderr goes to /dev/null (as the per-step calls discarded theirs), except stat's in KIND, which is
# the step's answer (as before): a reply holds the markers and nothing else.
# The board's /bin/sh has no awk / tr (host_board_shell_tools_test): the device script uses stat, md5sum, ls, cp,
# chmod, chcon, mv, restorecon, rm, printf and sh itself (${v%% *}, set --, case, read).
#
# rp_row <src> <dst> <mode> <label> <bak: none|always|changed> <from: stage|new>
#   0: done and read back.  1: RP_STEP names the first step that failed (LINKS KIND STAGE_MD5 CP NEW_MD5 CHMOD CHCON
#   BAK MV RESTORECON DST_KIND DST_MD5 DST_MODE DST_LABEL, or SEND / REPLY), RP_GOT what the board said, RP_CTX the label wanted;
#   the caller turns that into its own message and stops (deploy_all_init.sh abort, deploy_update.sh die), as before.
#   Callers set DRY_RUN (0/1), STAGE_DIR, hdc_t and to_win.  In a dry run nothing is sent: the plan is printed.

rp_q() { printf "'%s'" "$1"; }   # device paths come from the manifest: no quote in them (load_manifest)

RP_CA_LINK=/system/etc/security/cacerts            # K25 manages this link (deploy/cacerts_link.sh, T178) ...
RP_CA_DIR=/system/android/etc/security/cacerts     # ... to exactly this dir: K21's one exception

# rp_nonce -> RP_NONCE: 16 lowercase hex from /dev/urandom; 1 (RP_STEP=REPLY) when that fails -- an empty or short
# nonce would let another call's reply pass (K21 r2, Codex)
rp_nonce() {
    RP_NONCE=$(od -An -N8 -tx1 /dev/urandom 2>/dev/null | tr -d ' \n')
    [[ "$RP_NONCE" =~ ^[0-9a-f]{16}$ ]] && return 0
    RP_STEP=REPLY; RP_GOT="no nonce (od /dev/urandom gave '$RP_NONCE')"; return 1
}

# rp_links_sh <path>... -- device sh that sets L to the first path that must stop a write, or 0 (K21):
#   - a path ending in "/" is a dir leaf (it may be a directory); any other path must not be a directory
#     (a cp / mv onto a directory writes to an unchecked child);
#   - the path and every parent dir up to /: no symlink -- except RP_CA_LINK as a PARENT (or a dir leaf) when it links
#     to exactly RP_CA_DIR, whose own parent chain is then walked too (added here when any path lies under
#     RP_CA_LINK).  RP_CA_LINK as a file destination is never excepted (a mv / cp onto it would act on the dir).
#     The target is read with K25's sentinel (cacerts_link.sh ca_link_state): `$(readlink)` alone strips trailing
#     newlines, so a target of RP_CA_DIR plus a newline would compare equal (K21 r3, Codex).
# `[ -L ]`, `[ -d ]`, readlink, case and parameter expansion only (no awk / tr on the board).
rp_links_sh() {
    local q="" p ca=0
    for p in "$@"; do
        q+="$(rp_q "$p") "
        case "$p" in "$RP_CA_LINK"/*|"$RP_CA_LINK") ca=1 ;; esac
    done
    [ $ca = 1 ] && q+="$(rp_q "$RP_CA_DIR/") "
    printf '%s' "L=0; for Q in $q; do case \"\$Q\" in */) P=\${Q%/}; F=0 ;; *) P=\$Q; F=1; if [ -d \"\$P\" ] && [ ! -L \"\$P\" ]; then L=\$P; fi ;; esac; "
    printf '%s' "while [ -n \"\$P\" ] && [ \"\$L\" = 0 ]; do if [ -L \"\$P\" ]; then "
    printf '%s' "T=\$(readlink \"\$P\"; echo X); T=\${T%X}; T=\${T%?}; "
    printf '%s' "if [ \$F = 0 ] && [ \"\$P\" = '$RP_CA_LINK' ] && [ \"\$T\" = '$RP_CA_DIR' ]; then :; else L=\$P; fi; fi; "
    printf '%s' "F=0; P=\${P%/*}; done; done; "
}

# rp_guarded <path>... [-- <device command>] -- K21, ONE device call: the paths checked (rp_links_sh), and only then,
# in the same call, the command (its own output discarded).  Read strictly: `LINKS=0`, `CMD_RC=<n>` (with a command),
# then `__LINKS_END__ <nonce>` -- or `LINKS=<path>` then the end line; hdc's rc 0, nothing on its stderr, no NUL, a CR
# only as every line's CRLF.  0: checked, and the command (if any) exited 0; 1: RP_STEP=LINKS (RP_GOT the path; the
# command did not run), RP_STEP=CMD (the command ran and exited RP_CMD_RC, non-zero: K21 r3, Codex) or RP_STEP=REPLY.
# rp_guarded_rc: the same, but a command's non-zero rc is the caller's to judge (RP_CMD_RC; 0 returned).
rp_guarded() {
    rp_guarded_rc "$@" || return 1
    if [ -n "$RP_CMD_RC" ] && [ "$RP_CMD_RC" != 0 ]; then RP_STEP=CMD; RP_GOT=$RP_CMD_RC; return 1; fi
    return 0
}
rp_guarded_rc() {
    local paths=() cmd="" rf ef rc=0 lines=() j ncr=0 want
    RP_STEP=""; RP_GOT=""; RP_CMD_RC=""
    while [ $# -gt 0 ]; do
        if [ "$1" = "--" ]; then shift; cmd=$*; break; fi
        paths+=("$1"); shift
    done
    if [ "$DRY_RUN" = "1" ]; then RP_CMD_RC=0; return 0; fi
    rp_nonce || return 1
    local sh
    sh="$(rp_links_sh "${paths[@]}")echo \"LINKS=\$L\"; "
    [ -n "$cmd" ] && sh+="if [ \"\$L\" = 0 ]; then { $cmd ; } >/dev/null 2>&1; echo \"CMD_RC=\$?\"; fi; "
    sh+="echo '__LINKS_END__ $RP_NONCE'"
    rf=$(mktemp) || { RP_STEP=REPLY; RP_GOT="mktemp failed"; return 1; }
    ef=$(mktemp) || { rm -f "$rf"; RP_STEP=REPLY; RP_GOT="mktemp failed"; return 1; }
    hdc_t shell "$sh" > "$rf" 2> "$ef" || rc=$?
    if [ $rc -ne 0 ] || [ -s "$ef" ]; then
        RP_STEP=REPLY; RP_GOT="hdc shell rc $rc, stderr '$(head -c 200 "$ef" | cat -v)'"; rm -f "$rf" "$ef"; return 1
    fi
    rm -f "$ef"
    if [ "$(tail -c 1 "$rf" | od -An -tx1 | tr -d ' \n')" != 0a ] \
       || [ $(($(tr -d '\000' < "$rf" | wc -c))) -ne $(($(wc -c < "$rf"))) ]; then
        RP_STEP=REPLY; RP_GOT="not the guard's answer (no final newline, or a NUL): $(head -c 200 "$rf" | cat -v)"; rm -f "$rf"; return 1
    fi
    mapfile -t lines < "$rf"
    rm -f "$rf"
    for ((j = 0; j < ${#lines[@]}; j++)); do [ "${lines[$j]%$'\r'}" != "${lines[$j]}" ] && ncr=$((ncr + 1)); done
    if [ $ncr -ne 0 ] && [ $ncr -ne ${#lines[@]} ]; then RP_STEP=REPLY; RP_GOT="CR on $ncr of ${#lines[@]} lines"; return 1; fi
    for ((j = 0; j < ${#lines[@]}; j++)); do
        lines[$j]=${lines[$j]%$'\r'}
        case "${lines[$j]}" in *$'\r'*) RP_STEP=REPLY; RP_GOT="a CR inside line $((j + 1))"; return 1 ;; esac
    done
    if [ ${#lines[@]} -ge 2 ] && [ "${lines[0]}" != "LINKS=0" ] && [ "${lines[0]#LINKS=}" != "${lines[0]}" ] \
       && [ ${#lines[@]} -eq 2 ] && [ "${lines[1]}" = "__LINKS_END__ $RP_NONCE" ]; then
        RP_STEP=LINKS; RP_GOT=${lines[0]#LINKS=}; return 1
    fi
    if [ -n "$cmd" ]; then want=3; else want=2; fi
    if [ ${#lines[@]} -ne $want ] || [ "${lines[0]}" != "LINKS=0" ] || [ "${lines[$((want - 1))]}" != "__LINKS_END__ $RP_NONCE" ] \
       || { [ -n "$cmd" ] && ! [[ "${lines[1]}" =~ ^CMD_RC=[0-9]+$ ]]; }; then
        RP_STEP=REPLY; RP_GOT="not the guard's answer: $(printf '%s|' "${lines[@]}" | head -c 200 | cat -v)"; return 1
    fi
    [ -n "$cmd" ] && RP_CMD_RC=${lines[1]#CMD_RC=}
    return 0
}

# rp_links_check <path>... -- rp_guarded without a command: for a check that guards a write hdc cannot do in a
# shell call (`hdc file send`: the stage path is checked before the send, and again in the call that consumes it)
rp_links_check() { rp_guarded "$@"; }

# rp_refusal <what> [<when refused>] -- the message for an rp_guarded / rp_links_check failure, ending "(K21)".  The
# second argument (e.g. "nothing written") is added only to a LINKS refusal: only then is it known that the command
# did not run.
rp_refusal() {
    case "$RP_STEP" in
        LINKS) echo "a symlink (or a directory where a file goes) on the $1 path: $RP_GOT${2:+; $2} (K21)" ;;
        CMD)   echo "the $1 write failed on the board (rc $RP_GOT) (K21)" ;;
        *)     echo "no clear answer from the board for the $1 path check (the command may have run): $RP_GOT (K21)" ;;
    esac
}

# rp_ctx_plan <dst> <label> -> RP_CTXMODE (fixed | keep | restorecon) and RP_CTX (the fixed label, else empty)
rp_ctx_plan() {
    RP_CTX=""
    if [ "$2" != "-" ]; then
        RP_CTXMODE=fixed; RP_CTX="u:object_r:$2:s0"
    else
        case "$1" in /system/android/lib64/*) RP_CTXMODE=restorecon ;; *) RP_CTXMODE=keep ;; esac
    fi
}

# rp_device_script <stage> <dst> <md5> <mode> <bak> <from> <nonce>   (RP_CTXMODE / RP_CTX set by rp_ctx_plan)
rp_device_script() {
    local s d n w=$3 mode=$4 bak=$5 from=$6 nonce=$7 x
    s=$(rp_q "$1"); d=$(rp_q "$2"); n=$(rp_q "$2.new")
    x="e() { echo '__ROW_END__ $nonce'; exit 0; }; "
    local lk=("$2" "$2.new")
    [ "$bak" = none ] || lk+=("$2.bak")
    [ "$from" = stage ] && lk+=("$1")   # the staged file this call consumes: checked again here, after the send
    x+="$(rp_links_sh "${lk[@]}")"
    x+="echo \"LINKS=\$L\"; [ \"\$L\" = 0 ] || e; "
    if [ "$from" = stage ]; then
        x+="K=\$(stat -c %F $s 2>&1 | while IFS= read -r l || [ -n \"\$l\" ]; do printf %s \"\$l\"; done); echo \"KIND=\$K\"; "
        x+="[ \"\$K\" = 'regular file' ] || e; "
        x+="M=\$(md5sum $s 2>/dev/null); echo \"STAGE_MD5=\${M%% *}\"; [ \"\${M%% *}\" = $w ] || e; "
        x+="cp $s $n 2>/dev/null && rm -f $s 2>/dev/null; R=\$?; echo \"CP_RC=\$R\"; [ \$R = 0 ] || e; "
        x+="M=\$(md5sum $n 2>/dev/null); echo \"NEW_MD5=\${M%% *}\"; [ \"\${M%% *}\" = $w ] || e; "
    fi
    x+="chmod $mode $n 2>/dev/null; R=\$?; echo \"CHMOD_RC=\$R\"; [ \$R = 0 ] || e; "
    case "$RP_CTXMODE" in
        fixed) x+="C='$RP_CTX'; " ;;
        keep)  x+="set -- \$(ls -Z $d 2>/dev/null); case \"\$1\" in *:*) C=\$1 ;; *) C= ;; esac; echo \"OLDCTX=\$C\"; " ;;
        *)     x+="C=; " ;;
    esac
    x+="if [ -n \"\$C\" ]; then chcon \"\$C\" $n >/dev/null 2>&1; R=\$?; echo \"CHCON_RC=\$R\"; [ \$R = 0 ] || e; fi; "
    case "$bak" in
        always)  x+="if [ -f $d ]; then cp -a $d $d.bak 2>/dev/null; fi; R=\$?; echo \"BAK_RC=\$R\"; [ \$R = 0 ] || e; " ;;
        changed) x+="M=\$(md5sum $d 2>/dev/null); echo \"DST_MD5_BEFORE=\${M%% *}\"; "
                 x+="if [ \"\${M%% *}\" = $w ]; then echo BAK=KEPT; "
                 x+="else if [ -f $d ]; then cp -a $d $d.bak 2>/dev/null; fi; R=\$?; echo \"BAK_RC=\$R\"; [ \$R = 0 ] || e; fi; " ;;
    esac
    x+="mv -f $n $d 2>/dev/null; R=\$?; echo \"MV_RC=\$R\"; [ \$R = 0 ] || e; "
    [ "$RP_CTXMODE" = restorecon ] && x+="restorecon $d >/dev/null 2>&1; R=\$?; echo \"RESTORECON_RC=\$R\"; [ \$R = 0 ] || e; "
    x+="if [ -f $d ] && [ ! -L $d ]; then echo DST_KIND=file; else echo DST_KIND=other; fi; "
    x+="M=\$(md5sum $d 2>/dev/null); echo \"DST_MD5=\${M%% *}\"; "
    x+="echo \"DST_MODE=\$(stat -c %a $d 2>/dev/null)\"; "
    x+="if [ -n \"\$C\" ]; then set -- \$(ls -Z $d 2>/dev/null); echo \"DST_LABEL=\$1\"; fi; "
    x+="e"
    printf '%s' "$x"
}

# rp_parse <reply file> <md5> <mode> <bak> <from> <nonce> -- the strict read.  Walks the markers the device script
# prints, in its order and on its branches; 0 = every step succeeded, 1 = RP_STEP / RP_GOT (REPLY: not the device
# script's reply).
rp_parse() {
    local f=$1 w=$2 mode=$3 bak=$4 from=$5 nonce=$6 lines=() k=0 v j ncr=0
    RP_STEP=""; RP_GOT=""; RP_OLDCTX=""
    if [ ! -s "$f" ] || [ "$(tail -c 1 "$f" | od -An -tx1 | tr -d ' \n')" != 0a ]; then
        RP_STEP=REPLY; RP_GOT="the reply does not end in a newline (cut, or bytes after the end marker)"; return 1
    fi
    if [ $(($(tr -d '\000' < "$f" | wc -c))) -ne $(($(wc -c < "$f"))) ]; then
        RP_STEP=REPLY; RP_GOT="a NUL byte in the reply"; return 1
    fi
    mapfile -t lines < "$f"
    for ((j = 0; j < ${#lines[@]}; j++)); do [ "${lines[$j]%$'\r'}" != "${lines[$j]}" ] && ncr=$((ncr + 1)); done
    if [ $ncr -ne 0 ] && [ $ncr -ne ${#lines[@]} ]; then
        RP_STEP=REPLY; RP_GOT="$ncr of ${#lines[@]} lines end in CR: not one line ending"; return 1
    fi
    for ((j = 0; j < ${#lines[@]}; j++)); do
        lines[$j]=${lines[$j]%$'\r'}   # CRLF on every line: hdc on Windows
        case "${lines[$j]}" in *$'\r'*) RP_STEP=REPLY; RP_GOT="a CR inside line $((j + 1))"; return 1 ;; esac
    done
    rp_take() {   # rp_take KEY -> v (the value); a missing / other line is REPLY
        if [ $k -lt ${#lines[@]} ] && [ "${lines[$k]%%=*}" = "$1" ] && [ "${lines[$k]#*=}" != "${lines[$k]}" ]; then
            v=${lines[$k]#*=}; k=$((k + 1)); return 0
        fi
        RP_STEP=REPLY; RP_GOT="expected $1= at line $((k + 1)), got '${lines[$k]-<end of reply>}'"; return 1
    }
    rp_stop() {   # rp_stop STEP GOT: this step failed; the end marker must come next and last
        rp_end || return 1
        RP_STEP=$1; RP_GOT=$2; return 1
    }
    rp_end() {
        if [ $k -eq $((${#lines[@]} - 1)) ] && [ "${lines[$k]}" = "__ROW_END__ $nonce" ]; then return 0; fi
        RP_STEP=REPLY; RP_GOT="expected '__ROW_END__ $nonce' as the last line at line $((k + 1)), got '${lines[$k]-<end of reply>}' (${#lines[@]} lines)"
        return 1
    }
    rp_take LINKS || return 1; [ "$v" = 0 ] || { rp_stop LINKS "$v"; return 1; }
    if [ "$from" = stage ]; then
        rp_take KIND || return 1; [ "$v" = "regular file" ] || { rp_stop KIND "$v"; return 1; }
        rp_take STAGE_MD5 || return 1; [ "$v" = "$w" ] || { rp_stop STAGE_MD5 "$v"; return 1; }
        rp_take CP_RC || return 1; [ "$v" = 0 ] || { rp_stop CP "$v"; return 1; }
        rp_take NEW_MD5 || return 1; [ "$v" = "$w" ] || { rp_stop NEW_MD5 "$v"; return 1; }
    fi
    rp_take CHMOD_RC || return 1; [ "$v" = 0 ] || { rp_stop CHMOD "$v"; return 1; }
    local ctx=$RP_CTX
    if [ "$RP_CTXMODE" = keep ]; then
        rp_take OLDCTX || return 1; RP_OLDCTX=$v
        case "$v" in *:*) ctx=$v ;; "") ctx="" ;; *) RP_STEP=REPLY; RP_GOT="OLDCTX '$v' holds no ':'"; return 1 ;; esac
    fi
    RP_CTX=$ctx
    if [ -n "$ctx" ]; then rp_take CHCON_RC || return 1; [ "$v" = 0 ] || { rp_stop CHCON "$v"; return 1; }; fi
    case "$bak" in
        always) rp_take BAK_RC || return 1; [ "$v" = 0 ] || { rp_stop BAK "$v"; return 1; } ;;
        changed)
            rp_take DST_MD5_BEFORE || return 1
            if [ "$v" = "$w" ]; then
                [ "${lines[$k]-}" = "BAK=KEPT" ] || { RP_STEP=REPLY; RP_GOT="expected BAK=KEPT at line $((k + 1)), got '${lines[$k]-<end of reply>}'"; return 1; }
                k=$((k + 1)); RP_BAK_KEPT=1
            else
                rp_take BAK_RC || return 1; [ "$v" = 0 ] || { rp_stop BAK "$v"; return 1; }
            fi ;;
    esac
    rp_take MV_RC || return 1; [ "$v" = 0 ] || { rp_stop MV "$v"; return 1; }
    if [ "$RP_CTXMODE" = restorecon ]; then rp_take RESTORECON_RC || return 1; [ "$v" = 0 ] || { rp_stop RESTORECON "$v"; return 1; }; fi
    rp_take DST_KIND || return 1; local got_kind=$v
    rp_take DST_MD5 || return 1; local got_md5=$v
    rp_take DST_MODE || return 1; local got_mode=$v
    local got_lbl=""
    if [ -n "$ctx" ]; then rp_take DST_LABEL || return 1; got_lbl=$v; fi
    rp_end || return 1
    [ "$got_kind" = file ] || { RP_STEP=DST_KIND; RP_GOT=$got_kind; return 1; }
    [ "$got_md5" = "$w" ] || { RP_STEP=DST_MD5; RP_GOT=$got_md5; return 1; }
    if ! [[ "$got_mode" =~ ^[0-7]{3,4}$ ]] || [ $((8#$got_mode)) -ne $((8#$mode)) ]; then RP_STEP=DST_MODE; RP_GOT=$got_mode; return 1; fi
    if [ -n "$ctx" ] && [ "$got_lbl" != "$ctx" ]; then RP_STEP=DST_LABEL; RP_GOT=$got_lbl; return 1; fi
    return 0
}

rp_row() {
    local src=$1 dst=$2 mode=$3 label=$4 bak=$5 from=$6 bn want nonce rf ef out rc=0
    RP_STEP=""; RP_GOT=""; RP_BAK_KEPT=0
    rp_ctx_plan "$dst" "$label"
    bn=$(basename "$src")
    if [ "$DRY_RUN" = "1" ]; then
        echo "  [DRY] row $src -> $dst${RP_CTX:+ ($RP_CTX)}: $([ "$from" = stage ] && echo "send to $STAGE_DIR/$bn, ")one device call (mode $mode, .bak $bak, label $RP_CTXMODE)"
        return 0
    fi
    want=$(md5sum "$src" | cut -d' ' -f1)
    rp_nonce || return 1
    nonce=$RP_NONCE
    # K21: hdc file send writes into the stage path and cannot share a call with a shell check.  The stage dir is
    # checked in the guarded call that makes it (the callers' ensure_stage_dir / RP_STAGE_MADE); the file is sent to a
    # fresh name (<bn>.<nonce>), so no stale link can wait at it; the call that consumes it checks it again.  One device
    # call per row stays one (T195).
    RP_STAGE="$STAGE_DIR/$bn.$nonce"
    if [ "$from" = stage ]; then
        # failed: a non-zero rc (deploy_all_init.sh's test) or a fail / error line (deploy_update.sh's): either now
        out=$(hdc_t file send "$(to_win "$src")" "$RP_STAGE" 2>&1) || rc=$?
        if [ $rc -ne 0 ] || printf '%s' "$out" | grep -qi 'fail\|error'; then RP_STEP=SEND; RP_GOT=$out; return 1; fi
    fi
    # the reply is hdc's stdout alone; hdc's stderr goes to its own file and must be empty (hdc's own complaint, or a
    # byte that would end or split a reply line, #295 Codex r2) -- the device script's commands send theirs to /dev/null
    rf=$(mktemp) || { RP_STEP=REPLY; RP_GOT="mktemp failed"; return 1; }
    ef=$(mktemp) || { rm -f "$rf"; RP_STEP=REPLY; RP_GOT="mktemp failed"; return 1; }
    hdc_t shell "$(rp_device_script "$RP_STAGE" "$dst" "$want" "$mode" "$bak" "$from" "$nonce")" > "$rf" 2> "$ef" || rc=$?
    if [ $rc -ne 0 ]; then
        RP_STEP=REPLY; RP_GOT="hdc shell rc $rc: $(head -c 200 "$rf" | cat -v)$([ -s "$ef" ] && printf '; stderr: %s' "$(head -c 200 "$ef" | cat -v)")"
        rm -f "$rf" "$ef"; return 1
    fi
    if [ -s "$ef" ]; then
        RP_STEP=REPLY; RP_GOT="hdc wrote to stderr: $(head -c 200 "$ef" | cat -v)"; rm -f "$rf" "$ef"; return 1
    fi
    rm -f "$ef"
    if ! rp_parse "$rf" "$want" "$mode" "$bak" "$from" "$nonce"; then
        [ "$RP_STEP" = REPLY ] && RP_GOT="$RP_GOT; reply: $(head -c 200 "$rf" | cat -v)"
        rm -f "$rf"; return 1
    fi
    rm -f "$rf"
    return 0
}
