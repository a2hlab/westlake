#!/bin/bash
# fetch_missing_aosp_projects.sh — clone AOSP projects missing from the ECS
#                                  partial sync.
#
# ★ RELAY OPTION（本机中继下载 AOSP）: the dev machine CAN reach
#   android.googlesource.com while ECS cannot.  When the CN mirrors below are
#   queued/broken, download via the local machine as a relay:
#     1. dev>  git clone --depth 1 --branch <the ~/aosp manifest tag> \
#              https://android.googlesource.com/platform/<proj> <dir>
#     2. dev>  chmod -R u+w <dir> && cp -r <dir> "$AOSP_ROOT/<proj>"
#              (git pack files are 0444; scp recreates that mode remotely and
#              then fails mid-upload with "Permission denied" — 2026-08-04)
#     3. ecs>  git -C ~/aosp/<proj> config core.symlinks true && \
#              git -C ~/aosp/<proj> checkout -- .   # MANDATORY, BOTH parts —
#              Windows clones carry CRLF (3200+ files "modified", harfbuzz
#              2026-08-04) AND bake core.symlinks=false into .git/config, so
#              repo symlinks materialize as one-line text files even after a
#              Linux checkout (pcre2_chartables.c -> ".dist" broke the core
#              group at 25%, 2026-08-04).  Set the config FIRST, then checkout.
#
# Renamed 2026-07-23 from fetch_minikin_deps.sh: the mechanism was never
# minikin-specific, and once connectivity needed two more projects the old name
# would have lied about the contents.  Add a line to PROJECTS below; do not
# create a second fetch script.
#
# Context: ~/aosp/ on ECS is a partial repo sync.  Projects carrying
# groups="pdk*" in the master manifest were filtered out.  They ARE in the
# manifest, so fetching them is legitimate — always prefer this over writing a
# stand-in header under src/framework/ (that would be a copy needing manual
# upstream sync).  Check first:
#   grep "<module>" ~/aosp/.repo/manifests/default.xml
#
# Why not `repo sync`: repo caches /etc/gitconfig into /etc/.repo_gitconfig.json,
# which is root-owned here, so EVERY repo subcommand dies with
# "[Errno 1] Operation not permitted".  _SYSTEM_CONFIG is hardcoded in
# .repo/repo/git_config.py:77; GIT_CONFIG_NOSYSTEM=1 and the in-tree launcher do
# not help.  Do not chmod /etc — see memory feedback_ecs_caches_under_home.
#
# Mirror reality, measured 2026-07-23 (tool/compile.md §8.4):
#   android.googlesource.com   reachable from the DEV MACHINE, not from ECS
#   mirrors.tuna...            reachable from ECS but queued ~1000 deep (>1.5h);
#                              403 from the dev machine
#   mirrors.ustc...            serves a broken shallow pack for these tags
#   github.com/aosp-mirror     carries no packages/modules/* at all
# This script tries the mirrors ECS can reach.  When none works, clone on the
# dev machine from googlesource and scp the tree in — that is how DnsResolver
# and system/netd were obtained (tool/compile.md §8.5).
#
# Judging a mirror takes 12 seconds, not minutes: the FIRST progress event says
# it all.  "Receiving objects" = fine.  "Waiting in queue... (Position: N)" =
# switch mirrors.  Nothing at all = switch mirrors.  A queued clone leaves .git
# not growing, which looks identical to "slow" unless you check.
#
# Created 2026-04-11 per CLAUDE.md single-command-recovery rule.
set -e
AOSP_ROOT="${AOSP_ROOT:-$HOME/aosp}"
# Default branch = the tag the ~/aosp tree itself was synced at (read from its
# repo manifest), so a fetched project can never come from another AOSP release
# (the old hard-coded android-14.0.0_r1 would mix AOSP 14 sources into the
# AOSP 17 tree; R-067).  AOSP_BRANCH still overrides.
if [ -z "${AOSP_BRANCH:-}" ]; then
    AOSP_BRANCH=$(sed -n 's#.*revision="refs/tags/\([^"]*\)".*#\1#p' "$AOSP_ROOT/.repo/manifests/default.xml" 2>/dev/null | head -1)
    [ -n "$AOSP_BRANCH" ] || { echo "ERROR: cannot read the release tag from $AOSP_ROOT/.repo/manifests/default.xml; set AOSP_BRANCH" >&2; exit 1; }
fi
BRANCH="$AOSP_BRANCH"

# The release manifest is the authority on what this AOSP release contains.  A
# PROJECTS entry is fetched ONLY if the manifest declares it (at the manifest's
# revision $BRANCH); an entry the manifest does NOT declare is not part of this
# release, so it is recorded and skipped rather than guessed from a branch that
# may not exist — e.g. the pandora test repos (external/pandora/avatar,
# bt-test-interfaces) are NOT in the android-17.0.0_r1 manifest and carry only
# aml_* module-train branches, no android-17.0.0_r1 (CR-1 / CR-1a).  This is not
# a hidden skip list: if Soong actually needs a skipped project, the build fails
# loudly at analysis and we pin it to a module-train sha then.
MANIFEST_DIR="$AOSP_ROOT/.repo/manifests"
MANIFEST="$MANIFEST_DIR/default.xml"
[ -r "$MANIFEST" ] || { echo "ERROR: release manifest not readable: $MANIFEST (unknown = fail closed)" >&2; exit 1; }
# A build project is fetched ONLY if the release manifest declares it.  grep over
# XML mishandles comments, single-quoted attributes, <include>d files, and a
# truncated/malformed manifest; so parse it the way repo does (a real XML parser)
# and fail closed on ANY parse error, unreadable include, or empty project set
# (unknown = fail).  DECLARED_PATHS = the set of effective on-disk project paths
# (path= if present, else name=) — the exact location each would be fetched into.
# MANIFEST_DATA: one TSV row per declared project — <effective-path> <name>
# <revision> — where path is path= (else name=), name is the REMOTE repo, and
# revision is the project's own revision= (else the <default> revision).  The
# clone source and revision come from name+revision, NEVER from the on-disk path
# (name can differ from path; cloning $mirror/$path would fetch the wrong repo —
# a false success).  Fail closed on malformed/truncated XML, an <include> that
# does not resolve, or any element that can change the project set but this
# parser does not model (<remove-project>, <extend-project>).
MANIFEST_DATA="$(python3 - "$MANIFEST_DIR" <<'PY'
import os, sys, xml.etree.ElementTree as ET
mdir = sys.argv[1]
default_rev = None
projects = {}                     # path -> (name, revision-or-None)
seen, queue = set(), [os.path.join(mdir, "default.xml")]
try:
    while queue:
        f = queue.pop()
        rf = os.path.realpath(f)
        if rf in seen:
            continue
        seen.add(rf)
        root = ET.parse(f).getroot()          # raises on malformed/truncated/missing XML
        for e in root.iter():
            tag = e.tag
            if tag == "default":
                r = e.get("revision")
                if r and default_rev is None:
                    default_rev = r
            elif tag == "project":
                name = e.get("name")
                path = (e.get("path") or name)
                if path:
                    projects[path.strip("/")] = (name, e.get("revision"))
            elif tag == "include":
                n = e.get("name")
                if not n:
                    raise Exception("<include> without name")
                queue.append(os.path.join(mdir, n))   # missing file -> ET.parse raises -> fail closed
            elif tag in ("remove-project", "extend-project"):
                raise Exception("manifest uses <%s>; this parser does not model it (fail closed)" % tag)
except Exception as ex:
    sys.stderr.write("manifest parse error: %s\n" % ex)
    sys.exit(1)
if not projects:
    sys.stderr.write("no projects parsed from manifest\n")
    sys.exit(1)
def clean(r):
    for pre in ("refs/tags/", "refs/heads/"):
        if r.startswith(pre):
            return r[len(pre):]
    return r
for path, (name, rev) in sorted(projects.items()):
    r = rev or default_rev or ""
    if not name or not r:
        sys.stderr.write("project %r missing name or revision\n" % path)
        sys.exit(1)
    sys.stdout.write("%s\t%s\t%s\n" % (path, name, clean(r)))
PY
)" || { echo "ERROR: cannot parse the release manifest under $MANIFEST_DIR (unknown = fail closed)" >&2; exit 1; }
# Lookups over MANIFEST_DATA (awk, so bash 3.2 on mac works — no associative arrays).
manifest_declares() { printf '%s\n' "$MANIFEST_DATA" | awk -F'\t' -v p="$1" '$1==p{f=1} END{exit !f}'; }
project_name()      { printf '%s\n' "$MANIFEST_DATA" | awk -F'\t' -v p="$1" '$1==p{print $2; exit}'; }
project_rev()       { printf '%s\n' "$MANIFEST_DATA" | awk -F'\t' -v p="$1" '$1==p{print $3; exit}'; }

# One TSV line per entry skipped because the manifest does not declare it
# (path<TAB>reason<TAB>release) — a skip is never silent.  Default under
# AOSP_ROOT (per tree, no HOME collision); never inside .repo/ (a stray override
# must not be able to truncate the manifest).  Fail closed if it cannot be set up.
SKIP_RECORD="${FETCH_SKIP_RECORD:-$AOSP_ROOT/.fetch_missing_skipped.tsv}"
REC_DIR="$(cd "$(dirname "$SKIP_RECORD")" 2>/dev/null && pwd || true)"
REPO_DIR="$(cd "$AOSP_ROOT/.repo" 2>/dev/null && pwd || true)"
case "${REC_DIR:-/nonexistent}/" in
    "${REPO_DIR:-/no_repo_dir}/"*) echo "ERROR: refusing a skip record under $AOSP_ROOT/.repo (would risk the manifest): $SKIP_RECORD" >&2; exit 1;;
esac
mkdir -p "$(dirname "$SKIP_RECORD")" 2>/dev/null || true
: > "$SKIP_RECORD" 2>/dev/null || { echo "ERROR: cannot initialize skip record $SKIP_RECORD (unknown = fail closed)" >&2; exit 1; }
SKIPPED=0

MIRRORS=(
    "https://mirrors.tuna.tsinghua.edu.cn/git/AOSP/platform"
    "https://mirrors.ustc.edu.cn/aosp/platform"
)

# repo-manifest paths this build needs but the partial sync omitted.  Keep the
# reason on every line — a bare path invites deletion by someone who cannot tell
# what depends on it.
PROJECTS=(
    "frameworks/minikin"            # libminikin cross-compile (text layout)
    "external/harfbuzz_ng"          # minikin dependency
    "external/freetype"             # minikin dependency
    "packages/modules/DnsResolver"  # DnsProxydProtocol.h, included by
                                    # framework-connectivity's JNI source
    "system/netd"                   # NetdClient.h — the API AOSP net.c compiles
                                    # against; implemented for OH in
                                    # src/framework/retired/android-runtime/src/oh_netd_client.cpp
    "external/scudo"                # libc native allocator.  Without it `m libc`
                                    # dies at link time with "module libc missing
                                    # dependencies: ... libscudo ...".  Needed by
                                    # the direction-2 Bionic pipeline (zygote-x /
                                    # linker / libc / libart), not just one module.
    "external/gwp_asan"             # libc GWP-ASan hooks — same libc link error
                                    # names gwp_asan, gwp_asan_headers and
                                    # gwp_asan_crash_handler alongside libscudo.
    "external/arm-optimized-routines"
                                    # libc_nopthread needs libarm-optimized-
                                    # routines-string (optimised str*/mem*).
                                    # Surfaced right after scudo/gwp_asan were
                                    # supplied — same partial-sync class.
    "external/avb"                  # avb_testkey_rsa4096 + libavbtool.  With the
                                    # disabled_bp list abandoned (2026-08-04) the
                                    # pristine Virtualization/rialto/Android.bp is
                                    # analyzed again and its avb_add_hash_footer
                                    # panics soong (nil private_key path) when
                                    # this project is absent.  Analysis-only dep;
                                    # rialto itself is never built.
    "external/libxml2"              # libandroid (NDK core) shared_libs
                                    # names libxml2 — system_fonts.cpp parses
                                    # fonts.xml with it.  Probe build 2026-08-05:
                                    # "module libandroid missing dependencies:
                                    # libxml2".
    "external/libogg"               # libstagefright (reached from libandroid's
                                    # install closure via media chain) fails
                                    # with "module libstagefright missing
                                    # dependencies: libogg" (libandroid probe build,
                                    # 2026-08-05).
    "external/pandora/avatar"       # Bluetooth pandora test dir symlinks
    "external/pandora/bt-test-interfaces"
    "external/pandora/mmi2grpc"     # example.py into avatar/; a missing target
                                    # makes soong fail analysis with "module
                                    # source path ... does not exist" while
                                    # ls/git look perfectly fine.  Broken
                                    # symlinks are the third face of partial
                                    # sync (after missing modules and blanked
                                    # .bp); enumerate them with:
                                    #   find ~/aosp -name .git -prune -o -xtype l -print
                                    # NOTE "external/pandora" itself is NOT a
                                    # project — three separate pdk-group repos
                                    # live under that path (check the manifest
                                    # for name= before cloning).
    "system/ca-certificates"        # Android system CA store (files/*.0 pem).
                                    # conscrypt TrustedCertificateStore falls back
                                    # to $ANDROID_ROOT/etc/security/cacerts when
                                    # the conscrypt apex is absent
                                    # (TrustedCertificateStore.java:102-109);
                                    # without it every TLS handshake fails cert
                                    # validation (Toutiao "no network", 2026-08-14).
                                    # Data-only; nothing here is compiled.
    "system/timezone"               # tzdata prebuilts (tzdata audit, bionic_customize
                                    # _impl_design_v2.html 9.3): output_data/
                                    # {iana/tzdata, android/tzlookup.xml,
                                    # android/telephonylookup.xml,
                                    # version/tz_version} are deployed to
                                    # /system/android/etc/tz/ (Java world) and
                                    # symlinked for Bionic localtime.  Data-only;
                                    # nothing here is compiled.
    "external/mime-support"         # debian.mime.types — framework.jar java-res
                                    # via genrule debian.mime.types.minimized ->
                                    # filegroup mime.types.minimized ->
                                    # mimemap-res.jar (frameworks/base/mime).
                                    # Absent, ALLOW_MISSING_DEPENDENCIES dropped
                                    # it SILENTLY and the first MimeTypeMap use
                                    # threw "Failed to parse
                                    # /res/debian.mime.types" (Toutiao category
                                    # tab crash, 2026-08-18).  Data + awk genrule
                                    # only; nothing compiled.  groups="pdk".
    "system/bpf"                    # BPF stack (bpf_prog_headers, libbpf_bcc,
    "external/libbpf"               # libbpf_minimal) reached from
    "external/bcc"                  # libandroid_runtime via libtimeinstate
    "system/bpfprogs"               # (per-uid CPU time accounting).
    "external/FP16"                 # TFLite math stack, all five pulled in by
    "external/eigen"                # libtflite_static <- libtextclassifier <-
    "external/gemmlowp"             # libandroid_runtime (TextClassifier JNI runs
    "external/fft2d"                # on-device inference).  Soong reports them in
    "external/ruy"                  # one line: "external/FP16, external/eigen,
                                    # external/gemmlowp, fp16_headers, libfft2d,
                                    # libruy_static" — note fp16_headers/libfft2d/
                                    # libruy_static are MODULE names living in
                                    # external/FP16, external/fft2d, external/ruy.
    "external/vulkan-headers"       # vulkan_headers — libvulkan needs it, and
                                    # libhwui reaches libvulkan through the
                                    # frameworks/native graphics stack.
    "external/libogg"               # libogg — DT_NEEDED of libstagefright, which
                                    # the graphics group drags in through the
                                    # libhwui/libandroid_runtime media edge.
                                    # Surfaced at 40% of the graphics build.
    "external/perfetto"             # heapprofd_client_api — libart links it
                                    # (malloc hooks for heap profiling).  This
                                    # was the FIRST genuine missing dep of the
                                    # ART group; earlier rounds only saw
                                    # NOT_AVAILABLE_FOR_PLATFORM noise because
                                    # ART libs live in the ART apex and have no
                                    # platform install path (that is why the
                                    # art group builds intermediates .so
                                    # directly — see build_aosp_lib.sh
                                    # resolve_intermediate).
    "external/pcre"                 # libpcre2 — DT_NEEDED of libselinux, which
                                    # entered the tree with the stage-4.2
                                    # prefetch and is dragged into the core
                                    # group's install closure (libprocessgroup
                                    # et al).  Surfaced 2026-08-04 at 84% of
                                    # the core build.
    "system/libartpalette"          # defines module libartpalette-system — the
                                    # platform variant of art's libartpalette
                                    # names it in runtime_libs (dlopen edge), so
                                    # installing any ART-closure lib for
                                    # platform (even via libunwindstack ->
                                    # libdexfile) dies with "module
                                    # libartpalette missing dependencies:
                                    # libartpalette-system".  Lesson: when
                                    # hunting a module's home, grep the FULL
                                    # manifest by plausible PATHS — module
                                    # names never appear in manifests (cost us
                                    # five probes on 2026-08-04).
    "system/libprocinfo"            # procinfo/process.h — libdebuggerd needs it
                                    # (pulled into the libc/linker closure via
                                    # crash_dump).  The musl era faked this
                                    # module with a hand-written stand-in at
                                    # system/extras/libprocinfo (stub.cpp + one
                                    # header) which lacks process.h; that
                                    # stand-in is archived on ECS at
                                    # ~/musl_standins/system_extras_libprocinfo
                                    # (moved out of the soong scan scope to
                                    # avoid a duplicate "libprocinfo" module;
                                    # only the frozen musl unwindstack build at
                                    # cross_compile_arm32.sh:520 ever used it).
    "frameworks/wilhelm"            # libwilhelm (OpenSL ES).  app_process lists
                                    # it in shared_libs and its Android.bp says
                                    # why: it keeps new/delete resolution
                                    # consistent for apps (b/21032018).  Absent,
                                    # the zygote-x link stops with "module
                                    # app_process missing dependencies:
                                    # libwilhelm".  Dropping it from shared_libs
                                    # was rejected — that would leave zygote-x
                                    # with a DT_NEEDED list unlike real Android,
                                    # against the transparent-adaptation goal.
                                    # groups="pdk-cw-fs,pdk-fs" in the manifest.
    "system/libfmq"                 # fmq/MQDescriptorBase.h, reached through
                                    # libhidlbase -> android.hardware.media.omx@1.0
                                    # once libwilhelm joined the link.  Verified
                                    # to clear that error 2026-08-04.
                                    #
                                    # STOP LINE (2026-08-04).  The next wall after
                                    # this one is NOT another one-project fix:
                                    # libandroid_runtime wants ~20 more projects
                                    # (skia, pdfium, tensorflow headers,
                                    # flatbuffers, libtextclassifier, jpeg, giflib,
                                    # libhardware{,_legacy}, selinux, libmeminfo,
                                    # libmemunreachable, libvintf, system/media,
                                    # libsysprop, ...).  17 of 18 sampled paths are
                                    # absent: this ECS tree was only ever
                                    # provisioned for the musl-era build (Java
                                    # artifacts, host tools, a few cross-compiled
                                    # ART libs).  Bringing that closure in is impl
                                    # plan stage 4.2 work (native preload set built
                                    # from AOSP source), multi-GB via the dev-machine
                                    # relay — deliberately NOT started from inside a
                                    # zygote-x task.  Add those lines here when that
                                    # stage starts, one verified reason each.

    # ---- graphics group (build_aosp_lib.sh --group=graphics) ----------------
    # Checked by inner/compile_graphics.sh before it builds anything.
    "external/skia"                 # libskia — the foundation of libhwui
    "external/libjpeg-turbo"        # libjpeg

    # ---- libandroid_runtime (build_aosp_lib.sh --group=runtime) ------------
    # The framework JNI layer, and app_process's first shared_lib, so zygote-x
    # cannot link without it.  Soong reports these as module names; the mapping
    # to projects is kept in inner/aosp_lib/compile_android_runtime.sh, which checks them
    # before building.  All carry groups="pdk" — exactly the partial-sync filter.
    "external/pdfium"               # libpdfium
    "external/tensorflow"           # tensorflow_headers
    "external/flatbuffers"          # flatbuffer_headers
    "external/libtextclassifier"    # libtextclassifier_hash_{headers,static}
    "system/media"                  # libcamera_metadata + camera/include
                                    # + private/camera/include
    "external/giflib"               # libgif
    "external/scrypt"               # libscrypt_static
    "external/image_io"             # libimage_io
    "external/selinux"              # libselinux
    "hardware/libhardware"          # libhardware
    "hardware/libhardware_legacy"   # libhardware_legacy
    "system/memory/libmeminfo"      # libmeminfo + libdmabufinfo
    "system/memory/libmemunreachable"  # libmemunreachable
    "system/memory/libmemtrack"     # libmemtrack
    "system/libvintf"               # libvintf
    "system/server_configurable_flags"  # server_configurable_flags
)

# Clone one project from one mirror.  Returns 0 only if it actually completed;
# a queued mirror is reported distinctly so the caller moves on instead of
# waiting it out.
try_clone() {
    local mirror="$1" name_path="$2" rev="$3" dest="$4"
    local log rc
    log=$(mktemp "$HOME/.cache/fetch_aosp_probe.XXXXXX")
    set +e
    timeout 180 git clone --depth 1 --branch "$rev" --progress \
        "$mirror/$name_path" "$dest" > "$log" 2>&1
    rc=$?
    set -e
    if [ $rc -ne 0 ]; then
        if grep -q "Waiting in queue" "$log"; then
            echo "    queued on $(echo "$mirror" | cut -d/ -f3) — next mirror"
        else
            echo "    failed on $(echo "$mirror" | cut -d/ -f3): $(tail -1 "$log")"
        fi
        rm -rf "$dest"
    fi
    rm -f "$log"
    return $rc
}

mkdir -p "$HOME/.cache"
# Test seam: a space-separated PROJECTS_OVERRIDE replaces the list above so the
# host test can drive specific declared/undeclared/present/missing cases. Unset
# in production.
if [ -n "${PROJECTS_OVERRIDE:-}" ]; then
    echo "WARNING: PROJECTS_OVERRIDE is set — processing ONLY [$PROJECTS_OVERRIDE], not the full build set (test/debug use only)" >&2
    read -r -a PROJECTS <<< "$PROJECTS_OVERRIDE"
fi
for proj in "${PROJECTS[@]}"; do
    dest="$AOSP_ROOT/$proj"
    if [ -d "$dest/.git" ] && git -C "$dest" rev-parse HEAD >/dev/null 2>&1; then
        echo "OK: $proj already present"
        continue
    fi
    if ! manifest_declares "$proj"; then
        echo "SKIP: $proj — not a release-manifest project ($BRANCH); not required by this release, not fetched"
        printf '%s\t%s\t%s\n' "$proj" "not-in-release-manifest" "$BRANCH" >> "$SKIP_RECORD" \
            || { echo "ERROR: cannot record skip for $proj in $SKIP_RECORD (unknown = fail closed)" >&2; exit 1; }
        SKIPPED=$((SKIPPED+1))
        continue
    fi
    # Clone from the manifest's remote NAME at its effective REVISION — never the
    # on-disk path or a global tag (name can differ from path).  The CN mirrors
    # are AOSP /platform roots, so strip one leading "platform/" for their URL;
    # googlesource uses the full name.
    name="$(project_name "$proj")"; rev="$(project_rev "$proj")"
    [ -n "$name" ] && [ -n "$rev" ] || { echo "ERROR: $proj declared but missing name/revision (unknown = fail closed)" >&2; exit 1; }
    name_path="${name#platform/}"
    # An interrupted clone leaves a .git with no commits; git then refuses with
    # "already exists and is not an empty directory".
    [ -d "$dest" ] && rm -rf "$dest"
    echo "Fetching $proj  (repo $name @ $rev) ..."
    mkdir -p "$(dirname "$dest")"
    fetched=0
    for m in "${MIRRORS[@]}"; do
        if try_clone "$m" "$name_path" "$rev" "$dest"; then
            fetched=1
            break
        fi
    done
    if [ "$fetched" -ne 1 ]; then
        echo "ERROR: could not fetch $proj (repo $name @ $rev) from any mirror." >&2
        echo "       Clone it on the dev machine from" >&2
        echo "         https://android.googlesource.com/$name  (branch $rev)" >&2
        echo "       and scp the tree to $dest (tool/compile.md §8.5)." >&2
        echo "       Then run: git -C $dest checkout -- .   <-- MANDATORY." >&2
        echo "       A clone made on Windows has CRLF working-tree files;" >&2
        echo "       scp carries them over and every file reads as modified" >&2
        echo "       (measured 2026-07-23: 260 files in DnsResolver, 152 in" >&2
        echo "       netd).  Content is identical, but the noise breaks any" >&2
        echo "       later diff/patch against these trees." >&2
        exit 1
    fi
done
echo "fetch_missing: ${#PROJECTS[@]} listed, $SKIPPED skipped (not in release manifest $BRANCH; recorded in $SKIP_RECORD)"
echo "All release-manifest-declared projects present under $AOSP_ROOT"
