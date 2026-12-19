# build/inner/private_tmp.sh -- one private scratch directory for a build script run (sourced, bash).
#
# Replaces fixed or predictable /tmp names (/tmp/apk_installer_build, /tmp/<name>_$$, /tmp/lunch.log ...): those
# clobber or rm -rf another user's files and follow planted symlinks.
#
# private_tmp_make NAME VAR
#   mktemp -d "${TMPDIR:-/tmp}/NAME.XXXXXX", checked: mktemp's status, a non-empty absolute path of the expected
#   NAME.XXXXXX form directly under that TMPDIR, a directory.  A relative TMPDIR is joined to $PWD first (the script
#   may cd later).  The path goes to VAR (for the script's use) and to the readonly _NH_PRIVATE_TMP, which alone the
#   exit handler uses: code the script sources later (envsetup.sh, lunch) may reassign VAR without redirecting the
#   cleanup.  The EXIT handler, chained in front of an EXIT trap already set:
#     - exit status 0: removes that captured directory, only while it still is a directory (not a symlink) of the
#       NAME.XXXXXX form under the TMPDIR it was made in;
#     - any other status: keeps it for diagnosis and prints, to the script's original stderr (also when the failing
#       command ran with its output redirected), its path and the last lines of every *.err / *.log file in it;
#   then runs the chained traps -- each in a subshell, with the script's status in $? -- and exits with the script's
#   own status (a failed removal on success is a WARN; the status stays 0).
# private_tmp_keep_trap
#   After sourcing code that may set its own EXIT trap: if the trap is no longer this handler, chain the new one after
#   it and install the handler again.
# One private directory per script.  File descriptors 198 / 199 keep the original stdout / stderr.

_nh_read_exit_trap() {   # the command of the EXIT trap now set -> _nh_exit_cmd ("" if none)
    local cur
    cur=$(trap -p EXIT)
    _nh_exit_cmd=
    [ -n "$cur" ] || return 0
    trap() { _nh_exit_cmd=$2; }   # `trap -- 'CMD' EXIT` evaluated with its quoting intact: $2 is CMD
    eval "$cur"
    unset -f trap
}

_nh_private_tmp_exit() {
    local rc=$? f i
    set +e
    if [ "$rc" -eq 0 ]; then
        case "$_NH_PRIVATE_TMP" in
            "$_NH_PRIVATE_TMP_PREFIX"??????)
                if [ -d "$_NH_PRIVATE_TMP" ] && [ ! -L "$_NH_PRIVATE_TMP" ] && ! rm -rf -- "$_NH_PRIVATE_TMP"; then
                    echo "WARN: private scratch not (fully) removed: $_NH_PRIVATE_TMP" >&199
                fi ;;
        esac
    else
        {
            echo "private scratch kept for diagnosis (exit $rc): $_NH_PRIVATE_TMP (\$$_NH_PRIVATE_TMP_VAR)"
            for f in "$_NH_PRIVATE_TMP"/*.err "$_NH_PRIVATE_TMP"/*.log; do
                [ -s "$f" ] || continue
                echo "--- last lines of $f:"
                tail -n 20 "$f"
            done
        } >&199 2>&1
    fi
    # each chained trap sees the script's status in $? (as it would have as the only EXIT trap) and runs in a subshell,
    # so its own `exit` (e.g. `exit "$?"` evaluated after the handler's commands, or `exit 0`) cannot change the status
    i=0
    while [ "$i" -lt "${#_NH_CHAINED_EXIT_TRAPS[@]}" ]; do
        ( (exit "$rc"); eval "${_NH_CHAINED_EXIT_TRAPS[$i]}" )
        i=$((i + 1))
    done
    exit "$rc"
}

private_tmp_make() {
    local name="$1" var="$2" base="${TMPDIR:-/tmp}" d
    if [ -n "${_NH_PRIVATE_TMP:-}" ]; then
        echo "ERROR: private_tmp_make: this script already has its private directory" >&2
        return 1
    fi
    case "$base" in /*) ;; *) base="$PWD/$base" ;; esac
    # Keep exactly one separator before the template, including when TMPDIR is /.
    while [ "${base%/}" != "$base" ]; do base="${base%/}"; done
    if ! d=$(mktemp -d "$base/$name.XXXXXX"); then
        echo "ERROR: mktemp -d $base/$name.XXXXXX failed" >&2
        return 1
    fi
    case "$d" in
        "$base/$name."??????) ;;
        *) echo "ERROR: mktemp -d gave '$d', not $base/$name.XXXXXX" >&2; return 1 ;;
    esac
    if [ ! -d "$d" ] || [ -L "$d" ]; then
        echo "ERROR: mktemp -d gave '$d', not a directory" >&2
        return 1
    fi
    readonly _NH_PRIVATE_TMP="$d" _NH_PRIVATE_TMP_PREFIX="$base/$name." _NH_PRIVATE_TMP_VAR="$var"
    eval "$var=\$d"
    exec 198>&1 199>&2
    _NH_CHAINED_EXIT_TRAPS=()
    _nh_read_exit_trap
    [ -z "$_nh_exit_cmd" ] || _NH_CHAINED_EXIT_TRAPS+=("$_nh_exit_cmd")
    trap _nh_private_tmp_exit EXIT
}

private_tmp_keep_trap() {
    _nh_read_exit_trap
    if [ "$_nh_exit_cmd" != "_nh_private_tmp_exit" ]; then
        [ -z "$_nh_exit_cmd" ] || _NH_CHAINED_EXIT_TRAPS+=("$_nh_exit_cmd")
        trap _nh_private_tmp_exit EXIT
    fi
}
