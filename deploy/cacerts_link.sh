# shellcheck shell=bash
# cacerts_link.sh -- T178 (R-ADP-124): the AOSP certificate path for Flutter, shared by deploy_update.sh (P13.3) and
# deploy_all_init.sh (P13).  Sourced, never run.
#
# Flutter's BoringSSL (libflutter.so) takes trust anchors only from the hardcoded /system/etc/security/cacerts; OH
# keeps its own under /system/etc/security/certificates (other names).  The Android set is deployed to
# /system/android/etc/security/cacerts (manifest group cacerts) and a link at the AOSP path points at it.  Labels come
# from OUR file_contexts (zz_adapter_etc) by restorecon, never chcon (an OH relabel of a link fails silently, G11):
# the dir and the certificates system_etc_file (normal_hap: dir search / read, file read), the link etc_file
# (normal_hap: lnk_file read; it has none on system_etc_file).
#
# Order in a deploy: P7 (the shared step that creates every selected manifest row's directory, the cacerts dir and
# its parents included) -> P13: ca_preflight -> the cacerts group's writes (each row staged as <dst>.new, renamed) ->
# ca_apply.
#   ca_preflight, before any write of this step and of the cacerts group (P7 has already run):
#     - the board's file_contexts is byte-for-byte the one this deploy ships (md5), and no file_contexts.bin is as
#       new as it (libselinux label_file.c takes a .bin that is not older than the text);
#     - every component of the Android dir that exists is a real directory (a link anywhere on the path would
#       redirect the cacerts group's writes), and an absent one is reported by a listable parent;
#     - /system/etc/security is a real directory and the AOSP path in it is absent, or already a link to the
#       Android dir; anything else stops.
#   ca_apply: restorecon -R the dir, read back its label and EVERY entry (regular files only, each system_etc_file,
#     every expected certificate present by exact name, the listing complete); only then make the link (when absent),
#     restorecon it, read back its target and label.
# Every device write reports its own status (`; echo RC=$?`): hdc's exit code is that of the transport, always 0.
# Every probe must exit 0 and end with __END__; a missing marker, an empty or an unknown reply stops.  Nothing is
# removed.
# Known limit (shared deploy machinery, every group, older than this step; a generic guard is a separate card, K21):
# P7's directory creation runs BEFORE this preflight and does not itself refuse a symlink on the path; the group's
# "<dst>.new" staging runs after it, and the preflight checks the parent chain it is staged in (every component of
# the Android cacerts dir), not a pre-existing "<dst>.new" entry itself.
#
# The caller defines: ca_sh "<cmd>" (run on the board, stdout AND stderr, CR stripped), ca_die "<msg>" (fatal),
# ca_say "<msg>", CA_DRY (1 = dry run: writes are printed, nothing is read).

CA_LINK=/system/etc/security/cacerts
CA_DIR=/system/android/etc/security/cacerts
CA_FC=/system/etc/selinux/targeted/contexts/file_contexts
CA_PARENTS="/system/android /system/android/etc /system/android/etc/security"

# ca_w "<cmd>": one device write, judged by its device-side status.
ca_w() {
    local out
    if [ "$CA_DRY" = 1 ]; then ca_say "[DRY] $1"; return 0; fi
    out=$(ca_sh "$1; echo RC=\$?")
    [ "${out##*$'\n'}" = "RC=0" ] || ca_die "cacerts: '$1' failed on the board: ${out:-<no reply>}"
}

# ca_reply "<cmd>": the board's reply without its __END__ line.  The marker is printed only when the probe itself
# exits 0 (`{ cmd; } && echo __END__`); a missing marker, or one that is not the last line, stops.
ca_reply() {
    local out
    out=$(ca_sh "{ $1; } && echo __END__")
    case "$out" in
        __END__) CA_REPLY="" ;;
        *$'\n'__END__) CA_REPLY=${out%$'\n'__END__} ;;
        *) ca_die "cacerts: incomplete board reply to '$1': ${out:-<no reply>}" ;;
    esac
}

# ca_dir_state: CA_DIR_KIND = DIR | NONE.
ca_dir_state() {
    local p line want="" got="" kind="" none=0
    ca_reply "for p in $CA_PARENTS $CA_DIR; do if [ -L \$p ]; then echo \"K \$p LINK\"; elif [ -d \$p ]; then echo \"K \$p DIR\"; elif [ -e \$p ]; then echo \"K \$p OTHER\"; elif ls \${p%/*} >/dev/null 2>&1; then echo \"K \$p NONE\"; else echo \"K \$p UNREADABLE\"; fi; done"
    for p in $CA_PARENTS $CA_DIR; do want="${want}K $p "; done
    while IFS= read -r line; do
        case "$line" in
            "K "*" DIR") [ $none = 0 ] || ca_die "cacerts: $line under an absent parent" ; kind=DIR ;;
            "K "*" NONE") none=1; kind=NONE ;;
            *) ca_die "cacerts: the Android cacerts path is not plain directories: '$line'" ;;
        esac
        got="$got${line% *} "
    done <<< "$CA_REPLY"
    [ "$got" = "$want" ] || ca_die "cacerts: incomplete path probe: '$CA_REPLY'"
    case "$CA_REPLY" in
        "K /system/android DIR"$'\n'"K /system/android/etc DIR"$'\n'*) ;;
        *) ca_die "cacerts: /system/android/etc is not a directory on this board: '$CA_REPLY'" ;;
    esac
    CA_DIR_KIND=$kind
}

# ca_link_state: CA_LINK_KIND = N (absent) | OK (a link to CA_DIR); anything else stops.  The parent
# (/system/etc/security) must be a real directory, as on the Android side.  readlink's own trailing newline is cut by
# one character, so a target that itself ends in a newline cannot compare equal ("L <target>" with brackets).
ca_link_state() {
    ca_reply "if [ -L ${CA_LINK%/*} ]; then echo 'P LINK'; elif [ -d ${CA_LINK%/*} ]; then echo 'P DIR'; else echo 'P OTHER'; fi; if [ -L $CA_LINK ]; then t=\$(readlink $CA_LINK; echo X); t=\${t%X}; echo \"L <\${t%?}>\"; elif [ -e $CA_LINK ]; then echo E; elif ls ${CA_LINK%/*} >/dev/null 2>&1; then echo N; else echo UNREADABLE; fi"
    case "$CA_REPLY" in
        "P DIR"$'\n'N) CA_LINK_KIND=N ;;
        "P DIR"$'\n'"L <$CA_DIR>") CA_LINK_KIND=OK ;;
        "P DIR"$'\n'*) ca_die "cacerts: $CA_LINK is '${CA_REPLY#P DIR$'\n'}', not absent and not a link to $CA_DIR; refusing to touch it" ;;
        *) ca_die "cacerts: ${CA_LINK%/*} is not a plain directory: '$CA_REPLY'" ;;
    esac
}

# ca_contexts "<md5 of the file_contexts this deploy ships>"
ca_contexts() {
    [[ "$1" =~ ^[0-9a-f]{32}$ ]] || ca_die "cacerts: no checksum for the shipped file_contexts (got '$1')"
    ca_reply "md5sum $CA_FC"
    [[ "$CA_REPLY" =~ ^[0-9a-f]{32}\ \  ]] || ca_die "cacerts: no checksum from the board for $CA_FC: '$CA_REPLY'"
    [ "${CA_REPLY%% *}" = "$1" ] \
        || ca_die "cacerts: the board's file_contexts is not the one this deploy ships (board '${CA_REPLY%% *}', want $1): deploy file_contexts with policy.31 first"
    ca_reply "echo \"TXT \$(stat -c %Y $CA_FC)\"; if [ -e $CA_FC.bin ]; then echo \"BIN \$(stat -c %Y $CA_FC.bin)\"; else echo 'BIN NONE'; fi"
    # exactly "TXT <digits>" then "BIN NONE" or "BIN <digits>"; anything else (a lost line, an extra one) stops
    # Epoch seconds: 1-10 digits, so the test below cannot overflow.  Its own status still decides (an error takes the
    # else branch and stops): defence in depth, unreachable from a board reply under the 1-10 digit cap.
    local re=$'^TXT ([0-9]{1,10})\nBIN (NONE|[0-9]{1,10})$'
    [[ "$CA_REPLY" =~ $re ]] || ca_die "cacerts: cannot read the file_contexts times: '$CA_REPLY'"
    if [ "${BASH_REMATCH[2]}" != NONE ]; then
        if [ "${BASH_REMATCH[2]}" -lt "${BASH_REMATCH[1]}" ]; then
            :
        else
            ca_die "cacerts: $CA_FC.bin is not older than $CA_FC ('$CA_REPLY'): restorecon would use the stale binary rules"
        fi
    fi
}

# ca_preflight <mode> <file_contexts md5>; mode: group (the cacerts group writes next) | fconly (only file_contexts
# changed: an absent Android dir AND an absent link skip the step).  Sets CA_STATE = apply | skip.
ca_preflight() {
    CA_STATE=apply
    [ "$CA_DRY" = 1 ] && return 0
    ca_contexts "$2"
    ca_dir_state
    ca_link_state
    if [ "$CA_DIR_KIND" = NONE ] && [ "$1" = fconly ]; then
        [ "$CA_LINK_KIND" = N ] || ca_die "cacerts: $CA_LINK is a link but $CA_DIR is absent"
        CA_STATE=skip
        ca_say "cacerts link: neither $CA_DIR nor $CA_LINK on this board (cacerts never deployed), skipped"
    fi
}

# ca_apply "<expected certificate names, one per line>"
ca_apply() {
    local line n=0 name names="" lbl
    if [ "$CA_DRY" != 1 ]; then
        ca_dir_state
        [ "$CA_DIR_KIND" = DIR ] || ca_die "cacerts: $CA_DIR is not a directory after the cacerts group"
    fi
    ca_w "restorecon -R $CA_DIR"
    if [ "$CA_DRY" != 1 ]; then
        ca_reply "ls -ldZ $CA_DIR"
        case "$CA_REPLY" in
            d*" u:object_r:system_etc_file:s0 "*) ;;
            *) ca_die "cacerts: $CA_DIR is '$CA_REPLY', expected a system_etc_file directory" ;;
        esac
        # One line per entry: a name with any character outside [0-9a-f.] is refused on the board -- a newline could
        # pose as several lines, a carriage return would be stripped by the host's reply filter -- an
        # ls -Z failure or a label that is not "u:..." (toybox prints "?" with status 0) fails the probe, and so does a
        # listing that found no entry (an unreadable dir leaves the glob unexpanded): __END__ only after all of it.
        ca_reply "cd $CA_DIR || exit 1; ok=0; c=0; for f in * .[!.]* ..?*; do [ -e \"\$f\" ] || [ -L \"\$f\" ] || continue; c=\$((c + 1)); case \"\$f\" in *[!0-9a-f.]*) echo 'X <a name outside [0-9a-f.]>'; ok=1; continue ;; esac; if [ -L \"\$f\" ]; then echo \"X \$f\"; elif [ -f \"\$f\" ]; then z=\$(ls -Z \"\$f\") || ok=1; case \"\$z\" in u:*) ;; *) ok=1 ;; esac; echo \"F \$z\"; else echo \"X \$f\"; fi; done; [ \$ok = 0 ] && [ \$c -gt 0 ]"
        while IFS= read -r line; do
            [ -z "$line" ] && continue
            case "$line" in
                "F u:object_r:system_etc_file:s0 "*)
                    name=${line#F u:object_r:system_etc_file:s0 }
                    [[ "$name" =~ ^[0-9a-f]{8}\.[0-9]+$ ]] \
                        || ca_die "cacerts: $CA_DIR holds '$name', not a certificate name (<8 hex>.<n>)"
                    n=$((n + 1)); names="$names$name"$'\n' ;;
                *) ca_die "cacerts: $CA_DIR entry '$line' is not a system_etc_file regular file" ;;
            esac
        done <<< "$CA_REPLY"
        while IFS= read -r name; do
            [ -z "$name" ] && continue
            case $'\n'"$names" in *$'\n'"$name"$'\n'*) ;; *) ca_die "cacerts: $CA_DIR lacks $name" ;; esac
        done <<< "$1"
        [ $n -gt 0 ] || ca_die "cacerts: $CA_DIR is empty"
        ca_link_state
    else
        CA_LINK_KIND=N
    fi
    if [ "$CA_LINK_KIND" = N ]; then
        ca_w "ln -s $CA_DIR $CA_LINK"
    else
        ca_say "cacerts link: $CA_LINK already points at $CA_DIR, kept"
    fi
    ca_w "restorecon $CA_LINK"
    [ "$CA_DRY" = 1 ] && return 0
    ca_reply "t=\$(readlink $CA_LINK; echo X) || exit 1; t=\${t%X}; echo \"<\${t%?}>\""
    [ "$CA_REPLY" = "<$CA_DIR>" ] || ca_die "cacerts: $CA_LINK points at '$CA_REPLY', not $CA_DIR"
    ca_reply "ls -ldZ $CA_LINK"
    case "$CA_REPLY" in
        l*" u:object_r:etc_file:s0 "*) ;;
        *) ca_die "cacerts: $CA_LINK is '$CA_REPLY', expected an etc_file link" ;;
    esac
    ca_say "cacerts link: $CA_LINK -> $CA_DIR (etc_file), $n certificates system_etc_file"
}
