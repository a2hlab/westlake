#!/bin/bash
# === GUARD: internal helper, do not invoke directly ===
if [ "${BUILD_INNER_INVOKED}" != "1" ]; then
    echo "[GUARD] $(basename "$0") is an internal helper — invoke via build_*.sh / restore_after_sync.sh / etc." >&2
    echo "[GUARD] Escape hatch (debug only): BUILD_INNER_INVOKED=1 bash $(basename "$0")" >&2
    exit 2
fi
# === END GUARD ===
# ============================================================================
# compile_aosp_framework.sh — REAL Soong rebuild of full framework.jar
# ============================================================================
# 2026-07-20 血训修复：此前 build_aosp_fwk.sh --target=framework.jar「名不副实」——
# 它只把现成的 out/aosp_fwk/framework.jar 拿去烘焙 boot image，从不触发 Soong
# 重编 framework。结果：src/aosp_patches/ 下对 framework 源码（如 ViewRootImpl.java
# 的 BBQ null-guard）的修改永远编不进产物 —— out/aosp_fwk/framework.jar 一直
# 停留在 2026-04-29 的旧 Soong 产物，patch apply 后从没重编，直接被 boot image
# 烘焙进去，device 一直跑 patch 前代码。详见 doc/build_patch_log.html 2026-07-20。
#
# 本脚本用 AOSP Soong 真正重编 framework-minus-apex 的 d8 dex jar（= device 上的
# framework.jar），并 copy 到 out/aosp_fwk/framework.jar。
#
# 关键：用「精确 dex jar 输出文件」作 Soong target，而非 `m framework-minus-apex`
# module。后者会把 api-stubs-docs / metalava / py3-stdlib precompile 等大量无关
# 传递依赖拉进 ninja 图；本 ECS 环境缺 py3-launcher prebuilt，那些无关依赖会
# ninja fail（与 framework dex 编译无关）。精确 target 只编 javac framework +
# jarjar + d8 的真实子图，绕过它们。
#
# 三性（一键恢复）：
#   自包含 — 从干净 AOSP 树 + 已 apply 的 aosp_patches 出发即可（Soong 全解析）。
#   幂等   — Soong 增量：源码没变则秒过；cp 覆盖 out/aosp_fwk/framework.jar。
#   可追溯 — 每步 log；失败即 set -e 退出。
#
# Run location: Linux x86_64 cross-compile host (requires OH_ROOT and AOSP_ROOT)（AOSP Soong）。
# Output: out/aosp_fwk/framework.jar（含 src/aosp_patches/ 下所有 framework 源码修改）
# ============================================================================
set -eo pipefail

ADAPTER_ROOT="${ADAPTER_ROOT:-$HOME/adapter}"
AOSP_ROOT="${AOSP_ROOT:-$HOME/aosp}"
LUNCH_TARGET="${LUNCH_TARGET:-oh_adapter-cp2a-userdebug}"
JOBS="${JOBS:-8}"
for arg in "$@"; do
    case "$arg" in -j*) JOBS="${arg#-j}" ;; esac
done

# Soong 产物：framework-minus-apex 的 d8 后 dex jar（含 classes*.dex，即 device
# 上 /system/android/framework/framework.jar 的内容来源）。
# 关键：soong_ui --make-mode 的 target 必须是「相对 OUT_DIR 的路径」(out/soong/...)，
# 绝对路径会被判为 `ninja: unknown target`。故 build 用相对路径 REL、copy/校验用绝对。
SOONG_FWK_DEX_REL="out/soong/.intermediates/frameworks/base/framework-minus-apex/android_common/dex/framework.jar"
SOONG_FWK_DEX="$AOSP_ROOT/$SOONG_FWK_DEX_REL"
# SB-3 v2 (2026-08-18): also rebuild the turbine-combined HEADER jar in the same
# invocation.  compile_oh_adapter_framework.sh javac-compiles adapter.* against
# it; the dex-jar target alone does NOT regenerate it (turbine is a downstream-
# compile dep, not a dex dep), so a framework API-surface change (e.g.
# LayoutParams.ohSurfaceInsets) left it stale and broke the adapter jar build —
# and on a fresh tree it would be missing entirely (recovery-chain gap).
# AOSP 17 uses stem "framework" and a separate headers-only module.
SOONG_FWK_TURBINE_REL="out/soong/.intermediates/frameworks/base/framework-minus-apex-headers/android_common/turbine-combined/framework.jar"
SOONG_FWK_TURBINE="$AOSP_ROOT/$SOONG_FWK_TURBINE_REL"
OUT_JAR="$ADAPTER_ROOT/out/aosp_fwk/framework.jar"

echo "=============================================="
echo "framework.jar — REAL Soong rebuild"
echo "=============================================="
echo "  AOSP_ROOT     = $AOSP_ROOT"
echo "  LUNCH_TARGET  = $LUNCH_TARGET"
echo "  Soong target  = $SOONG_FWK_DEX"
echo "  OUT_JAR       = $OUT_JAR"

if [ ! -d "$AOSP_ROOT/build" ]; then
    echo "ERROR: AOSP source not found at $AOSP_ROOT" >&2
    exit 1
fi

# ---- Soong build (精确 dex jar target, 绕过 py3/api-docs 无关依赖) ----
echo "[P1 build] soong_ui --make-mode (precise dex jar target, bypasses api-docs/py3)..."
cd "$AOSP_ROOT"
# envsetup / lunch 内部引用大量可能未定义的 shell 变量 -> 临时关 set -u（本脚本用
# set -eo，未开 -u，这里显式说明依赖此前提）。
set +u
source build/envsetup.sh >/dev/null 2>&1
lunch "$LUNCH_TARGET" >/dev/null 2>&1
set -u 2>/dev/null || true
# The Soong env must stay identical across build scripts: the shared definition
# (R-068) also keeps the partial-sync switches unset (R-003).
source "$ADAPTER_ROOT/build/inner/aosp_soong_env.sh"
aosp_soong_env
# zipalign (host tool, P4 below) is built in the same Soong run (T177): no recipe step built it, so a fresh
# tree stopped at P4 AFTER P2 had already copied the unaligned jar into out/ (T46 clean room).
build/soong/soong_ui.bash --make-mode "-j$JOBS" "$SOONG_FWK_DEX_REL" "$SOONG_FWK_TURBINE_REL" zipalign

if [ ! -f "$SOONG_FWK_DEX" ]; then
    echo "ERROR: Soong did not produce $SOONG_FWK_DEX" >&2
    exit 1
fi
if [ ! -f "$SOONG_FWK_TURBINE" ]; then
    echo "ERROR: Soong did not produce $SOONG_FWK_TURBINE (adapter jar javac prerequisite)" >&2
    exit 1
fi

ZIPALIGN="$AOSP_ROOT/out/host/linux-x86/bin/zipalign"
[ -x "$ZIPALIGN" ] || { echo "ERROR: $ZIPALIGN missing although P1 asked Soong for it (m zipalign)" >&2; exit 1; }

# ---- Stage beside out/aosp_fwk/framework.jar; publish only after P4 verified it (T177) ----
# P2-P4 used to edit out/aosp_fwk/framework.jar in place, so a failure in P3 or P4 left an unaligned or
# MIME-less jar where the tracked one had been (T46 clean room run1).  The staged copy lives in the same
# directory so the final mv is a rename; any exit before the publish removes it.
echo "[P2 copy] Soong dex jar -> staged framework.jar"
mkdir -p "$(dirname "$OUT_JAR")"
STAGE_JAR="$(dirname "$OUT_JAR")/.framework.staging.$$.jar"
trap 'rm -f "$STAGE_JAR" "$STAGE_JAR.aligned"' EXIT
cp -f "$SOONG_FWK_DEX" "$STAGE_JAR"

# ---- MIME resource completeness gate (2026-08-18) ----
# external/mime-support (manifest groups="pdk") was absent from the partial
# sync; ALLOW_MISSING_DEPENDENCIES silently dropped :debian.mime.types.minimized
# out of mimemap-res.jar, so framework.jar shipped without res/debian.mime.types
# and the first MimeTypeMap use threw "RuntimeException: Failed to parse
# /res/debian.mime.types" on the app main thread (Toutiao category-tab crash).
# The project is now listed in fetch_missing_aosp_projects.sh; a build from a
# complete tree carries the entry natively and this gate is a no-op check.  On
# a stale tree the gate injects the genrule output as a pure zip-resource
# append — classes*.dex bytes stay untouched, so the deployed boot image (which
# validates per-dex checksums, not the jar container) stays valid.
echo "[P3 gate] res/debian.mime.types present in framework.jar"
MIME_N=$(unzip -l "$STAGE_JAR" | grep -c 'res/debian\.mime\.types' || true)
if [ "$MIME_N" = "0" ]; then
    echo "  entry missing — building debian.mime.types.minimized and injecting"
    if [ ! -d "$AOSP_ROOT/external/mime-support" ]; then
        echo "ERROR: external/mime-support absent — run inner/fetch_missing_aosp_projects.sh" >&2
        exit 1
    fi
    build/soong/soong_ui.bash --make-mode debian.mime.types.minimized zipalign   # every Soong run asks for it (T177)
    MIME_GEN=$(find "$AOSP_ROOT/out/soong/.intermediates/external/mime-support" \
                    -name 'debian.mime.types' -type f 2>/dev/null | head -1)
    if [ -z "$MIME_GEN" ]; then
        echo "ERROR: genrule built but no debian.mime.types under .intermediates/external/mime-support" >&2
        exit 1
    fi
    MIME_STAGE=$(mktemp -d)
    mkdir -p "$MIME_STAGE/res"
    cp "$MIME_GEN" "$MIME_STAGE/res/debian.mime.types"
    (cd "$MIME_STAGE" && zip -q "$STAGE_JAR" res/debian.mime.types)
    rm -rf "$MIME_STAGE"
fi
MIME_N=$(unzip -l "$STAGE_JAR" | grep -c 'res/debian\.mime\.types' || true)
if [ "$MIME_N" -lt 1 ]; then
    echo "ERROR: framework.jar still lacks res/debian.mime.types after injection" >&2
    exit 1
fi
echo "  OK — res/debian.mime.types present ($MIME_N entry)"

# ---- Dex alignment (2026-11-13) ----
# The Soong file copied above is the pre-zipalign dex jar: its stored
# classes*.dex start at unaligned offsets.  dex2oat (default
# --copy-dex-files=true = kOnlyIfCompressed) cannot map such dex from the jar
# and copies all of it into boot-framework.vdex (48.8 MB on 2026-11-12, every
# other BCP vdex together ~0.3 MB), which the full device system partition
# pays for twice.  AOSP ships BCP jars zipaligned; do the same here.  Must be
# the LAST zip edit: any later append (like the MIME injection above) breaks
# the alignment.  Only the container changes: every classes*.dex keeps its CRC.
echo "[P4 align] zipalign -p 4 framework.jar (dex mapped from the jar, not copied into the vdex)"
dex_crcs() { unzip -v "$1" | awk '$NF ~ /^classes[0-9]*\.dex$/ {print $NF, $7}' | sort; }
CRC_BEFORE=$(dex_crcs "$STAGE_JAR")
[ -n "$CRC_BEFORE" ] || { echo "ERROR: no classes*.dex in the staged framework.jar" >&2; exit 1; }
if "$ZIPALIGN" -c -p 4 "$STAGE_JAR" >/dev/null 2>&1; then
    echo "  already aligned"
else
    "$ZIPALIGN" -f -p 4 "$STAGE_JAR" "$STAGE_JAR.aligned"
    mv -f "$STAGE_JAR.aligned" "$STAGE_JAR"
fi
"$ZIPALIGN" -c -p 4 "$STAGE_JAR" >/dev/null 2>&1 || { echo "ERROR: the staged framework.jar is still not aligned" >&2; exit 1; }
CRC_AFTER=$(dex_crcs "$STAGE_JAR")
[ "$CRC_BEFORE" = "$CRC_AFTER" ] || { echo "ERROR: classes*.dex CRCs changed by zipalign" >&2; exit 1; }
echo "  OK — aligned, $(echo "$CRC_AFTER" | wc -l) dex entries, CRCs unchanged"

# Publish: never into a directory (mv would nest the jar inside it and "succeed") and never over a symlink, live
# or dangling (mv would replace the link, not the file it names); check what landed.
if [ -L "$OUT_JAR" ] || { [ -e "$OUT_JAR" ] && [ ! -f "$OUT_JAR" ]; }; then
    echo "ERROR: $OUT_JAR is a symlink or not a regular file; not publishing over it" >&2
    exit 1
fi
STAGE_SHA=$(sha256sum < "$STAGE_JAR")
mv -f "$STAGE_JAR" "$OUT_JAR"
[ ! -L "$OUT_JAR" ] && [ -f "$OUT_JAR" ] && [ "$(sha256sum < "$OUT_JAR")" = "$STAGE_SHA" ] \
    || { echo "ERROR: $OUT_JAR is not the verified jar after publishing" >&2; exit 1; }
trap - EXIT
echo "  published: $OUT_JAR"

# ---- Report ----
echo "[P5 done]"
FWK_MD5=$(md5sum "$OUT_JAR" | awk '{print $1}')
SOONG_MTIME=$(date -r "$SOONG_FWK_DEX" +%Y-%m-%d_%H:%M 2>/dev/null || echo unknown)
echo "DONE — framework.jar rebuilt from Soong"
echo "  md5           = $FWK_MD5"
echo "  Soong mtime   = $SOONG_MTIME"
echo "  NOTE: BCP jar changed -> boot image MUST be re-baked (build_boot_image.sh)"
