#!/bin/bash
# === GUARD: internal helper, do not invoke directly ===
if [ "${BUILD_INNER_INVOKED}" != "1" ]; then
    echo "[GUARD] $(basename "$0") is an internal helper — invoke via build_*.sh / restore_after_sync.sh / etc." >&2
    echo "[GUARD] Escape hatch (debug only): BUILD_INNER_INVOKED=1 bash $(basename "$0")" >&2
    exit 2
fi
# === END GUARD ===
# [DEPRECATED Phase 1 — 2026-05-21] BCP jar via build_aosp_fwk.sh, runtime jar via build_adapter.sh.
echo "[DEPRECATED] $(basename "$0") is wrapped by build_aosp_fwk.sh and build_adapter.sh — Phase 4 will split" >&2
# ============================================================================
# 重复犯错警示 (oh-adapter-framework.jar 编译，调改前必读)
# ============================================================================
#
# [G1] dual source dirs 陷阱 — 改源码后必须同步两个目录
#   现象：在 $ADAPTER_ROOT/src\framework\core\java\OHEnvironment.java 改了代码，
#         scp 到 ECS 的 ~/adapter/src/framework/，编出来的 oh-adapter-framework.jar
#         里反编译看依然是旧代码；md5 没变。
#   根因：本脚本的 javac 输入是 ~/aosp/device/adapter/oh_adapter_framework/java/，
#         不是 ~/adapter/src/framework/。两个目录是各自独立副本，靠 pre-flight rsync
#         同步 adapter.* 类。漏 rsync 就漏改动。
#   措施：本脚本顶部已加 pre-flight rsync ~/adapter/src/framework/**/adapter/* →
#         ~/aosp/device/adapter/oh_adapter_framework/java/adapter/。改 OHEnvironment
#         等 adapter.* 包的代码后必须 scp + 跑本脚本，单独 javac 不够。
#         （memory: feedback_dual_source_dirs_trap.md）
#
# [G2] AppSpawnXInit.class 不属于 oh-adapter-framework.jar
#   现象：jar 编出来后 device 启动报 com.android.internal.os.AppSpawnXInit
#         not found / 类加载死循环。
#   根因：2026-04-17 架构切分：BCP oh-adapter-framework.jar 只放 adapter.* 包；
#         方向二两个 jar 均不含 AppSpawnXInit（2026-08-07 起退役，进程初始化由 OhZygoteConnection 承担）
#         (PathClassLoader 加载，非 BCP)。误打进 oh-adapter-framework.jar 会让
#         BCP 锁住一个频繁修改的类，每次改都强迫 boot image 重建。
#   措施：本脚本 post-flight 断言 AppSpawnXInit.class 不在产物里；不要绕过。
#
# [G3] 输出唯一目录 = out/app-bridge/（2026-04-30 决定）
#   现象：见 gen_boot_image.sh G1。
#   措施：永远不把 oh-adapter-framework.jar 输出/复制到 out/aosp_fwk/。
#         只输出 out/app-bridge/oh-adapter-framework.jar；deploy 脚本也只从这里读。
#         （memory: project_b41_framework_jar_abandoned.md）
#
# [G4] javac 不抓 .java timestamp 变化 — 改代码后要清 class cache
#   现象：源码改了重跑本脚本，jar 里的 .class 字节码不变。
#   根因：javac 只看 -d 目录里的 .class 是否存在，不比较 .java mtime；增量编译
#         的"增量"维度是 javac 自己的依赖图，不是 mtime。
#   措施：源码修改后要么 --clean 一把，要么改的 .java 对应的 .class 手工删除。
#         本脚本 --clean 模式会 wipe class cache。
#
# ============================================================================
# compile_oh_adapter_framework.sh — canonical build for oh-adapter-framework.jar
#
# Why not Soong? `m oh-adapter-framework` is blocked by unrelated analysis errors
# in AOSP (frameworks_base_packages_SystemUI_license etc.). Direct javac against
# turbine header jars bypasses those errors and produces a valid jar in seconds.
#
# Inputs:
#   $AOSP_ROOT/device/adapter/oh_adapter_framework/java/**/*.java    (source tree)
#   framework-minus-apex.jar                                         (turbine header jar)
#   core-oj.jar, core-libart.jar                                     (turbine header jars)
#
# Output:
#   $ADAPTER_ROOT/out/app-bridge/oh-adapter-framework.jar               (authoritative)
#
# Exit codes:
#   0 success
#   1 prerequisite missing (javac / header jars)
#   2 compile error (left in $LOG for inspection)
#   3 jar packaging error
#
# Usage:
#   bash build/build_adapter.sh --target=oh-adapter-framework.jar                  # full rebuild
#   bash build/build_adapter.sh --target=oh-adapter-framework.jar --clean          # wipe class cache first
#   BUILD_INNER_INVOKED=1 bash build/inner/app-bridge/compile_oh_adapter_framework.sh --verify         # assert AppSpawnXInit in output
#
# Created: 2026-04-11 as the real fix for gap 7 / jar stale state.
set -euo pipefail

# Own directory -- used to source compile_apex_module.sh for apex_classpath().
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# The package/class scanner beside this script, fixed now: the sourced compile_apex_module.sh sets its own SCRIPT_DIR
# (build/inner/aosp_fwk), and verify_framework_jar runs after that (cross-compile verification).
LIST_JAVA_PACKAGES="$SCRIPT_DIR/ListJavaPackages.java"

ADAPTER_ROOT="${ADAPTER_ROOT:-$HOME/adapter}"
AOSP_ROOT="${AOSP_ROOT:-$HOME/aosp}"

CLEAN=0
VERIFY_ONLY=0
for arg in "$@"; do
    case "$arg" in
        --clean)  CLEAN=1 ;;
        --verify) VERIFY_ONLY=1 ;;
        *) echo "Unknown arg: $arg" >&2; exit 1 ;;
    esac
done

JAVAC="$AOSP_ROOT/prebuilts/jdk/jdk21/linux-x86/bin/javac"
JAR="$AOSP_ROOT/prebuilts/jdk/jdk21/linux-x86/bin/jar"
SRC_DIR="$AOSP_ROOT/device/adapter/oh_adapter_framework/java"
# AB_OUT, not OUT_DIR: OUT_DIR is Soong's own variable and is exported on some build
# hosts (when caller exports OUT_DIR=out).  This script starts no Soong today: it
# sources compile_apex_module.sh only for apex_classpath(), and that file's main()
# (the part that runs Soong) is guarded against running when sourced.  Renamed to
# keep the rule (no build script assigns OUT_DIR) and in case a sourced helper
# starts Soong later.  R-INFRA-012.
AB_OUT="$ADAPTER_ROOT/out/app-bridge"
OUT_JAR="$AB_OUT/oh-adapter-framework.jar"
CLASS_DIR="$ADAPTER_ROOT/out/app-bridge/classes"
LOG="$ADAPTER_ROOT/out/app-bridge/compile.log"

# ----------------------------------------------------------------------------
# Turbine header jars (produced by Soong as a side-effect of normal builds)
# ----------------------------------------------------------------------------
# One definition shared with build_adapter.sh's up-front check (adapter_jar_inputs.sh, T177).
source "$SCRIPT_DIR/adapter_jar_inputs.sh"
FWK_JAR="$ADAPTER_JAR_FWK_HEADERS"
CORE_OJ_JAR="$ADAPTER_JAR_CORE_OJ"
CORE_LIBART_JAR="$ADAPTER_JAR_CORE_LIBART"
# android.telecom.* (AOSP 17 mainline, not in framework-minus-apex) now comes from
# framework-telecom, a registered mainline module on MAINLINE_CP via apex_classpath
# (R-039; replaces the temporary R-033 compile-only stubs jar).

# ----------------------------------------------------------------------------
# Pre-flight
# ----------------------------------------------------------------------------
echo "=============================================="
echo "oh-adapter-framework.jar build"
echo "=============================================="
echo "  AOSP_ROOT    = $AOSP_ROOT"
echo "  ADAPTER_ROOT = $ADAPTER_ROOT"
echo "  SRC_DIR      = $SRC_DIR"
echo "  OUT_JAR      = $OUT_JAR"


# ----------------------------------------------------------------------------
# 2026-04-27 双源目录陷阱修补：以 ~/adapter/src/framework/ 为唯一权威源
# ----------------------------------------------------------------------------
# 项目存在两个并行的源代码位置：
#   (A) ~/adapter/src/framework/<area>/java/...              ← 工程权威（开发编辑这里）
#   (B) $AOSP_ROOT/device/adapter/oh_adapter_framework/   ← 编译实际读取
# 历史上需要每改 (A) 一次都手动 cp 到 (B)，多次因此漏改导致编译产物保留旧字节码、
# 三方 md5 检查全部"通过"但运行时行为不变（2026-04 排查 attachApplication 真路由时
# 浪费完整一轮）。
# Pre-flight 自动从 (A) 同步到 (B)：仅同步 package 以 "adapter." 开头的类（
# 这些是 BCP oh-adapter-framework.jar 的合法成员），com.android.internal.os.*
# 已随 appspawn-x 退役，android.* 归 adapter-mainline-stubs.jar 管，
# 都不属于本 jar，跳过。
# 详见 memory/feedback_dual_source_dirs_trap.md
#
# 2026-08-14 合并：oh-adapter-runtime.jar 已退役。
# Route B 之后本 BCP jar 不进 boot image（gen_boot_image.sh G7），改任何
# adapter 类都只需重编本 jar + push + 杀 zygote——"搬出 BCP 避免 boot image
# 重烘焙"的动机消失，AppSchedulerBridge 并回本 jar。排除机制保留（空清单）。
BCP_EXCLUDE_BASENAMES=(
)
is_bcp_excluded() {
    local base="$1"
    for ex in "${BCP_EXCLUDE_BASENAMES[@]}"; do
        [ "$base" = "$ex" ] && return 0
    done
    return 1
}

ADAPTER_FRAMEWORK_SRC_ROOT="${ADAPTER_FRAMEWORK_SRC_ROOT:-$ADAPTER_ROOT/src/framework}"
framework_source_dir="$ADAPTER_FRAMEWORK_SRC_ROOT"
framework_min_depth=3
if [ ! -d "$framework_source_dir" ]; then
    framework_source_dir="$SRC_DIR"
    framework_min_depth=1
fi
if [ "$VERIFY_ONLY" = "1" ] && [ ! -f "$OUT_JAR" ]; then
    echo "  FAIL: $OUT_JAR does not exist"
    exit 1
fi
framework_sources=$(find "$framework_source_dir" -mindepth "$framework_min_depth" -name '*.java' -not -path '*/retired/*')

# host_java: the JDK that runs ListJavaPackages.java here.  Linux: AOSP's linux-x86 JDK beside $JAVAC.  macOS (where
# dexdump is the darwin one too): $JAVA_HOME, else Homebrew's openjdk, else a stated failure (T121's order) -- the
# linux-x86 java cannot run there.  A candidate counts only if `java -version` runs: a JAVA_HOME naming AOSP's linux-x86
# JDK exists and is executable, but fails with "Exec format error" (#222 review r4).  Resolved once, before the build
# exports JAVA_HOME as AOSP's linux-x86 JDK.
host_java() {
    case "${FRAMEWORK_HOST_OSTYPE:-$OSTYPE}" in
        darwin*) ;;
        *) printf '%s\n' "${JAVAC%/javac}/java"; return 0 ;;
    esac
    local candidate
    for candidate in "${JAVA_HOME:+$JAVA_HOME/bin/java}" "${HOMEBREW_OPENJDK:-/opt/homebrew/opt/openjdk}/bin/java"; do
        if [ -n "$candidate" ] && "$candidate" -version > /dev/null 2>&1; then
            printf '%s\n' "$candidate"
            return 0
        fi
    done
    echo "[ERROR] macOS: no JDK to run ListJavaPackages.java (set JAVA_HOME, or install Homebrew openjdk)" >&2
    return 1
}
HOST_JAVA=$(host_java) || exit 1

verify_framework_jar() {
    local jar="$1" jar_entries dex_info dex_bytes expected
    local sdk_host=linux
    if [[ "$OSTYPE" == darwin* ]]; then sdk_host=darwin; fi
    local dexdump="$AOSP_ROOT/prebuilts/sdk/tools/$sdk_host/bin/dexdump"
    jar_entries=$(unzip -Z1 "$jar") || return 2
    if ! awk '$0 == "classes.dex" { dex++; next } !/^META-INF\/(MANIFEST\.MF)?$/ { unexpected++ }
              END { exit (dex != 1 || unexpected != 0) }' <<< "$jar_entries"; then
        echo "  FAIL: expected one classes.dex entry and no .class entries"
        return 2
    fi
    dex_bytes=$(unzip -p "$jar" classes.dex | wc -c) || return 2
    if [ "$dex_bytes" -lt 50000 ]; then
        echo "  FAIL: classes.dex only $dex_bytes bytes (expected at least 50000)"
        return 2
    fi
    expected=$("$HOST_JAVA" "$LIST_JAVA_PACKAGES" --classes "${BCP_EXCLUDE_BASENAMES[@]}" <<< "$framework_sources") || return 2
    if [ -z "$expected" ]; then
        echo "  FAIL: no expected framework classes found in $framework_source_dir"
        return 2
    fi
    dex_info=$("$dexdump" -n "$jar") || {
        echo "  FAIL: dexdump cannot read classes.dex"
        return 2
    }
    if ! awk -v quote="'" '
        /^ *Class descriptor *:/ {
            if ($NF == quote "Ladapter/core/OHEnvironment;" quote) required++
            if ($NF == quote "Lcom/android/internal/os/AppSpawnXInit;" quote) retired++
        }
        END { exit (required != 1 || retired != 0) }
    ' <<< "$dex_info"; then
        echo "  FAIL: expected OHEnvironment and no AppSpawnXInit in classes.dex"
        return 2
    fi
    # D8 may generate synthetic classes. Every declared top-level type must survive.  Roster and descriptors are
    # compared byte for byte (UTF-8 names; from 986b8862).
    if ! LC_ALL=C awk -v quote="'" '
        NR == FNR { expected[$0] = 1; next }
        /^ *Class descriptor *:/ {
            name = $NF
            if (substr(name, 1, 1) == quote && substr(name, length(name), 1) == quote)
                delete expected[substr(name, 2, length(name) - 2)]
        }
        END {
            for (name in expected) {
                print "  FAIL: missing framework class " name
                missing = 1
            }
            exit missing
        }
    ' <(printf '%s\n' "$expected") - <<< "$dex_info"; then   # both inputs: the roster, then dexdump on stdin
        return 2
    fi
}

if [ "$VERIFY_ONLY" = "1" ]; then
    echo ""
    echo "Verify mode: checking existing jar..."
    verify_framework_jar "$OUT_JAR"
    echo "Verify: PASS"
    exit 0
fi

for f in "$JAVAC" "$JAR"; do
    [ -f "$f" ] || { echo "ERROR: prerequisite missing: $f" >&2; exit 1; }
done
adapter_jar_inputs_check || { echo "ERROR: prerequisite missing: AOSP class jars (see above)" >&2; exit 1; }

if [ -d "$ADAPTER_FRAMEWORK_SRC_ROOT" ]; then
    echo ""
    echo "Pre-flight: syncing $ADAPTER_FRAMEWORK_SRC_ROOT/*/java → $SRC_DIR (adapter.* only)"
    mkdir -p "$SRC_DIR"
    sync_count=0
    skip_count=0
    runtime_skip_count=0
    # Every adapter.* path the authoritative tree maps to; used by the prune
    # step below.
    declare -A expected_dst=()
    package_rows=$("$HOST_JAVA" "$LIST_JAVA_PACKAGES" <<< "$framework_sources") || {
        echo "[ERROR] Could not parse framework Java packages" >&2
        exit 1
    }
    while IFS= read -r row; do
        [ -n "$row" ] || continue
        pkg=${row%%$'\t'*}
        src=${row#*$'\t'}
        if [ -z "$pkg" ]; then
            echo "  Skipping default-package source: $src"
            continue
        fi
        # Only adapter.* classes belong in oh-adapter-framework.jar
        case "$pkg" in
            adapter.*) ;;
            *) skip_count=$((skip_count + 1)); continue ;;
        esac
        # Per-file exclusion: classes moved to oh-adapter-runtime.jar
        base=$(basename "$src")
        if is_bcp_excluded "$base"; then
            runtime_skip_count=$((runtime_skip_count + 1))
            # Remove stale copy from BCP src tree (otherwise old version
            # lingers and gets compiled in next run).
            pkg_path="${pkg//.//}"
            stale="$SRC_DIR/$pkg_path/$base"
            [ -f "$stale" ] && rm -f "$stale"
            continue
        fi
        pkg_path="${pkg//.//}"
        dst_dir="$SRC_DIR/$pkg_path"
        dst="$dst_dir/$base"
        expected_dst["$dst"]=1
        mkdir -p "$dst_dir"
        if ! cmp -s "$src" "$dst" 2>/dev/null; then
            cp "$src" "$dst"
            sync_count=$((sync_count + 1))
        fi
    done <<< "$package_rows"
    echo "  Synced $sync_count files (skipped $skip_count non-BCP packages, $runtime_skip_count BCP-excluded → runtime jar)"

    # 2026-11-04 (R-037): the copy above never deleted anything, so a class
    # removed from the authoritative tree lingered here and was still compiled
    # (AudioServiceUnsupportedBase.java survived its R-027 deletion and broke
    # the AOSP 17 build).  Prune every adapter.* source with no authoritative
    # counterpart so (B) is an exact mirror of (A) for this package.
    prune_count=0
    if [ -d "$SRC_DIR/adapter" ]; then
        staged_sources=$(find "$SRC_DIR/adapter" -name '*.java')
        while IFS= read -r f; do
            [ -z "$f" ] && continue
            if [ -z "${expected_dst[$f]+x}" ]; then
                echo "  pruned $f (no source under $ADAPTER_FRAMEWORK_SRC_ROOT)"
                rm -f "$f"
                prune_count=$((prune_count + 1))
            fi
        done <<< "$staged_sources"
    fi
    echo "  Pruned $prune_count orphan file(s)"
else
    echo "WARN: $ADAPTER_FRAMEWORK_SRC_ROOT not found — falling back to whatever is in $SRC_DIR"
fi

# 2026-04-17 architectural change: AppSpawnXInit.java is REMOVED from the BCP
# oh-adapter-framework.jar. Adapter-project Java code that changes frequently
# (formerly AppSpawnXInit — retired outright 2026-08-07, superseded by OhZygoteConnection) lives in a
# separate non-BCP oh-adapter-runtime.jar built by compile_oh_adapter_runtime.sh,
# loaded at runtime via DexClassLoader. This keeps the BCP jar stable so
# boot image never needs rebuild when adapter preload code iterates.
# Ensure no leftover copy pollutes the AOSP mirror tree.
APPSPAWN_AOSP_STALE="$SRC_DIR/com/android/internal/os/AppSpawnXInit.java"
if [ -f "$APPSPAWN_AOSP_STALE" ]; then
    rm -f "$APPSPAWN_AOSP_STALE"
    echo "  Purged stale AOSP-tree copy: $APPSPAWN_AOSP_STALE"
fi
# Clean up empty com/android/internal/os dir if present
rmdir "$SRC_DIR/com/android/internal/os" 2>/dev/null || true
rmdir "$SRC_DIR/com/android/internal" 2>/dev/null || true
rmdir "$SRC_DIR/com/android" 2>/dev/null || true
rmdir "$SRC_DIR/com" 2>/dev/null || true

# ----------------------------------------------------------------------------
# Compile
# ----------------------------------------------------------------------------
mkdir -p "$AB_OUT"
# 2026-04-30 方向 2：每次都清 CLASS_DIR — 否则 BCP_EXCLUDE 移除某类后，旧 .class
# 残留在 CLASS_DIR 里被 d8 误打进 BCP jar，违反搬迁意图（设备同时存在两份相同
# class，一份 BCP 一份 PathClassLoader）。
rm -rf "$CLASS_DIR"
mkdir -p "$CLASS_DIR"
: > "$LOG"

# Collect every .java — note this glob must recurse into subdirs
SRC_LIST=$(mktemp "$AB_OUT/.oh_fwk_srcs.XXXXXX")
trap 'rm -f -- "$SRC_LIST"' EXIT
find "$SRC_DIR" -name '*.java' > "$SRC_LIST"
NUM_SRCS=$(wc -l < "$SRC_LIST")
echo ""
echo "Compiling $NUM_SRCS Java sources..."

# Mainline (APEX) modules an adapter may extend -- e.g. ConnectivityManagerAdapter
# extends android.net.IConnectivityManager.Stub, which lives in
# framework-connectivity, NOT in framework-minus-apex.jar.  The list and the
# class-jar resolution both come from compile_apex_module.sh so the compile
# classpath and the set of deployed BCP segments cannot drift apart.
source "$SCRIPT_DIR/../aosp_fwk/compile_apex_module.sh"
echo "Resolving complete mainline classpath before javac..."
MAINLINE_CP="$(apex_classpath)" || exit 1
CP="$FWK_JAR:$CORE_OJ_JAR:$CORE_LIBART_JAR:$MAINLINE_CP"
printf '%s\n' "$CP" > "$AB_OUT/compile.classpath"

if ! "$JAVAC" \
        -d "$CLASS_DIR" \
        --release 17 \
        -classpath "$CP" \
        -encoding UTF-8 \
        -Xmaxerrs 10000 \
        @"$SRC_LIST" \
        > "$LOG" 2>&1; then
    echo "COMPILE FAILED — see $LOG"
    echo ""
    echo "First 30 lines of log:"
    head -30 "$LOG"
    exit 2
fi

NUM_CLASSES=$(find "$CLASS_DIR" -name '*.class' | wc -l)
echo "  OK: $NUM_CLASSES .class files produced"

# ----------------------------------------------------------------------------
# 2026-04-17: dex the .class files into classes.dex
# Reason: dex2oat building boot-oh-adapter-framework.oat against a .class-only
# jar produces a non-executable OAT. At runtime musl dlopen refuses to load
# such OAT files ("DlOpen does not support non-executable loading") and the
# boot-image checksum validation aborts. Dexing upfront gives dex2oat real
# bytecode to AOT-compile into executable sections. See
# doc/retired/design/infra/liboh_android_runtime_design.html.1a for the full diagnosis.
# ----------------------------------------------------------------------------
D8="$AOSP_ROOT/out/host/linux-x86/bin/d8"
if [ ! -x "$D8" ]; then
    echo "ERROR: d8 not found at $D8 — build it: cd ~/aosp && m d8 -j16" >&2
    exit 2
fi
DEX_DIR="$ADAPTER_ROOT/out/app-bridge/framework-dex"
rm -rf "$DEX_DIR"
mkdir -p "$DEX_DIR"

echo ""
echo "Dexing .class → classes.dex (d8)..."
# Use the AOSP 17 default JDK for both javac and the d8 launcher.
export JAVA_HOME="$AOSP_ROOT/prebuilts/jdk/jdk21/linux-x86"
export PATH="$JAVA_HOME/bin:$PATH"
CLASS_FILES=$(find "$CLASS_DIR" -name '*.class')
D8_MODULE_LIBS=()
IFS=: read -ra D8_MODULE_JARS <<< "$MAINLINE_CP"
for module_jar in "${D8_MODULE_JARS[@]}"; do
    D8_MODULE_LIBS+=(--lib "$module_jar")
done
if ! "$D8" \
        --release \
        --min-api 37 \
        --output "$DEX_DIR" \
        --lib "$CORE_OJ_JAR" \
        --lib "$CORE_LIBART_JAR" \
        --lib "$FWK_JAR" \
        "${D8_MODULE_LIBS[@]}" \
        $CLASS_FILES \
        >> "$LOG" 2>&1; then
    echo "  FAIL — see $LOG"
    tail -30 "$LOG"
    exit 2
fi
if [ ! -f "$DEX_DIR/classes.dex" ]; then
    echo "  FAIL: d8 did not produce classes.dex"
    exit 2
fi
DEX_SIZE=$(stat -c%s "$DEX_DIR/classes.dex")
echo "  OK: classes.dex = $DEX_SIZE bytes"

# ----------------------------------------------------------------------------
# Package
# ----------------------------------------------------------------------------
echo ""
echo "Packaging jar (classes.dex-only; .class files excluded)..."
staging=$(mktemp -d "$AB_OUT/.framework-jar.XXXXXX")
trap 'rm -f -- "$SRC_LIST"; rm -rf -- "$staging"' EXIT
staged_jar="$staging/oh-adapter-framework.jar"
(cd "$DEX_DIR" && "$JAR" --date=1980-01-01T00:00:02Z -c -f "$staged_jar" classes.dex)

if [ ! -f "$staged_jar" ]; then
    echo "ERROR: jar packaging failed" >&2
    exit 3
fi
verify_framework_jar "$staged_jar"

JAR_SIZE=$(stat -c%s "$staged_jar")
if [ -d "$OUT_JAR" ]; then
    echo "ERROR: expected a JAR file path, found a directory: $OUT_JAR" >&2
    exit 1
fi
mv -f -- "$staged_jar" "$OUT_JAR"

echo ""
echo "=============================================="
echo "DONE — oh-adapter-framework.jar built"
echo "  $OUT_JAR"
echo "  $JAR_SIZE bytes, classes.dex=1 (dex=$DEX_SIZE bytes, src=$NUM_CLASSES classes)"
echo ""
echo "Next: bash deploy/deploy_update.sh --only-files=<jar>   # deploy_package retired 2026-04-14"
echo "=============================================="
