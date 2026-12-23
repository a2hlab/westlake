#!/bin/bash
# === GUARD: internal helper, do not invoke directly ===
if [ "${BUILD_INNER_INVOKED}" != "1" ]; then
    echo "[GUARD] $(basename "$0") is an internal helper — invoke via build_*.sh / restore_after_sync.sh / etc." >&2
    echo "[GUARD] Escape hatch (debug only): BUILD_INNER_INVOKED=1 bash $(basename "$0")" >&2
    exit 2
fi
# === END GUARD ===
# Direction 2 (2026-08-06): revived from bkup/adapter-20260803-musl-final; invoked
# via build_ohos_service.sh --target=apk_installer (build_adapter.sh is retired).
# Standalone compilation of apk_installer for arm64 (aarch64-linux-ohos, musl)
# Uses OH clang + OH system libraries directly (bypasses GN/ninja)
# 2026-11-05: ported from ARM32 / rk3568 to arm64 / wukong100 (DAYU600):
# product output dir from OH_PRODUCT_NAME, aarch64 target + sysroot + compiler-rt,
# libraries searched only in the per-part output dirs (a --build-target OH build
# has no packages/phone/system/lib*).  The library stays musl on purpose: it runs
# inside the OH BMS (foundation) and installd (installs) service processes.
set -o pipefail

OH="${OH_ROOT:-$HOME/oh}"
ADAPTER="${ADAPTER_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)}"
O="$ADAPTER/out/app-bridge"

CXX=$OH/prebuilts/clang/ohos/linux-x86_64/llvm/bin/clang++

OH_OUT="$OH/out/${OH_PRODUCT_NAME:-rk3568}"
if [ ! -d "$OH_OUT" ]; then echo "ERROR: OH output dir not found: $OH_OUT"; exit 1; fi

# Compile/link flags follow OH's own aarch64 musl targets (e.g. libinstalls in
# out/<product>/obj/.../installs.ninja): --sysroot is obj/third_party/musl, the
# musl arch include dir comes first, and -D__MUSL__ -D_LIBCPP_HAS_MUSL_LIBC tell
# libc++ it sits on musl (nullptr_t, abs() overloads ...).
MUSL=$OH_OUT/obj/third_party/musl
SR=$MUSL/usr
ML=$SR/lib/aarch64-linux-ohos

mkdir -p $O

echo "=========================================="
echo "  apk_installer compilation (arm64)"
echo "=========================================="

# Include paths
A="${AOSP_ROOT:-$HOME/aosp}"
INC="-I$ADAPTER/src/framework/app-bridge/package-manager/jni \
-I$ADAPTER/src/framework/app-bridge/core/include \
-I$OH/base/startup/init/interfaces/innerkits/include \
-I$OH/foundation/bundlemanager/bundle_framework/interfaces/inner_api/appexecfwk_base/include \
-I$OH/foundation/bundlemanager/bundle_framework/services/bundlemgr/include \
-I$OH/foundation/bundlemanager/bundle_framework/services/bundlemgr/include/installd \
-I$OH/foundation/bundlemanager/bundle_framework/interfaces/inner_api/appexecfwk_core/include"

# Dynamically add all BMS subdirectory includes
# Recursively add ALL BMS include directories + common log/utils
BMS_INC=$(find $OH/foundation/bundlemanager/bundle_framework -type d -name 'include' 2>/dev/null | grep -v test | sed 's/^/-I/' | tr '\n' ' ')
# Also add BMS subdirs (quick_fix, aot, etc. that contain headers without 'include' dir)
BMS_INC="$BMS_INC $(find $OH/foundation/bundlemanager/bundle_framework/services/bundlemgr/include -mindepth 1 -type d 2>/dev/null | grep -v test | sed 's/^/-I/' | tr '\n' ' ')"
BMS_INC="$BMS_INC $(find $OH/foundation/bundlemanager/bundle_framework/interfaces/inner_api/appexecfwk_base/include -mindepth 1 -type d 2>/dev/null | sed 's/^/-I/' | tr '\n' ' ')"
# minizip dirs MUST come BEFORE BMS_INC so our `#include <zip.h>` picks
# minizip's zip.h, not OH's bundle_framework/.../zip/include/zip.h (which
# transitively pulls event_handler.h not available cross-arch).
# (2026-11-05: the rk3568-era innerkits/ohos-arm/ability_base/want/include entry
#  is dropped -- out/wukong100/innerkits/ohos-arm64 has no ability_base; the want
#  headers come from the ability_base source include dirs below.)
INC="-I$OH/third_party/zlib/contrib/minizip -I$OH/third_party/zlib $INC $BMS_INC
-I$OH/third_party/openssl/include \
-I$OH_OUT/obj/third_party/openssl/build_all_generated/include \
-I$OH/base/hiviewdfx/hilog/interfaces/native/innerkits/include \
-I$OH/commonlibrary/c_utils/base/include \
-I$OH/foundation/communication/ipc/interfaces/innerkits/ipc_core/include \
-I$OH/foundation/ability/ability_base/interfaces/kits/native/want/include \
-I$OH/foundation/ability/ability_base/interfaces/kits/native/uri/include \
-I$OH/foundation/ability/ability_base/interfaces/inner_api/base/include \
-I$OH/foundation/ability/ability_base/interfaces/inner_api/uri/include \
-I$A/frameworks/base/libs/androidfw/include \
-I$A/system/core/include \
-I$A/system/core/libutils/include \
-I$A/system/logging/liblog/include \
-I$A/system/libbase/include \
-I$A/system/incremental_delivery/incfs/util/include \
-I$A/system/core/libutils/include \
-I$OH/foundation/bundlemanager/bundle_framework/interfaces/inner_api/appexecfwk_core/include/bundlemgr \
-I$OH/utils/native/base/include \
-I$OH/commonlibrary/c_utils/base/include \
-I$OH/foundation/communication/ipc/interfaces/innerkits/ipc_core/include \
-I$A/external/fmtlib/include \
-I$A/frameworks/native/include \
-I$OH/third_party/json/include \
-I$OH/base/security/access_token/interfaces/innerkits/accesstoken/include \
-I$OH/base/security/access_token/interfaces/innerkits/token_setproc/include \
-I$OH/base/startup/init/interfaces/innerkits/include/syspara \
-I$OH/base/notification/common_event_service/interfaces/inner_api"

# Direction 2 (2026-08-07): the src/framework/bionic-compat/ include block is
# GONE — that tree no longer exists in the repo.  so_symbol_rewriter.cpp (its
# only consumer here) was retired (since removed from the repo):
# in the single-Bionic app process there is no libbc.so, so the install-time
# DT_NEEDED rewrite + symbol rename would only sabotage dlopen.  This library
# itself still targets musl on purpose — it runs inside the OH BMS service
# process (explicit direction-2 keep, apk_installation_design_v3).
# installer_musl_toolchain_compat.h is no longer force-included (2026-11-05): it
# was a hand-written stand-in for the missing -D_LIBCPP_HAS_MUSL_LIBC (own
# nullptr_t / __promote, early <math.h>).  With the flags aligned to OH native it
# is redundant and its early <math.h> collides with libc++ (std::abs).  Retired to
# src/framework/retired/package-manager-jni/, moved on 2026-11-13 to
# bkup/ab_20261113_framework_retired/package-manager-jni/.
CFLAGS="--target=aarch64-linux-ohos -march=armv8-a --sysroot=$MUSL -I$SR/include/aarch64-linux-ohos \
-D__MUSL__ -D_LIBCPP_HAS_MUSL_LIBC \
-fPIC -O2 -std=c++17 -D__OHOS__ -DOH_ADAPTER_APK_READ_VIEWS \
-include sys/types.h \
-Wno-unused-parameter -Wno-missing-field-initializers -Wno-error -Wno-macro-redefined -Wno-c++11-narrowing"

# compiler-rt builtins for aarch64-linux-ohos (outlined atomics, 128-bit integer
# helpers etc.); OH ships it under prebuilts/clang.
BUILTINS="$OH/prebuilts/clang/ohos/linux-x86_64/llvm/lib/clang/15.0.4/lib/aarch64-linux-ohos/libclang_rt.builtins.a"

SRCS="$ADAPTER/src/framework/app-bridge/package-manager/jni/apk_manifest_parser.cpp \
$ADAPTER/src/framework/app-bridge/package-manager/jni/axml_parser.cpp \
$ADAPTER/src/framework/app-bridge/package-manager/jni/apk_installer.cpp \
$ADAPTER/src/framework/app-bridge/package-manager/jni/arsc_resolver.cpp \
$ADAPTER/src/framework/app-bridge/package-manager/jni/permission_mapper.cpp \
$ADAPTER/src/framework/app-bridge/package-manager/jni/apk_signature_verifier.cpp \
$ADAPTER/src/framework/app-bridge/package-manager/jni/apk_install_signature.cpp \
$ADAPTER/src/framework/app-bridge/package-manager/jni/apk_xuser_grant.cpp \
$ADAPTER/src/framework/app-bridge/package-manager/jni/apk_page_process.cpp \
$ADAPTER/src/framework/app-bridge/package-manager/jni/oh_adapter_install_apk_c_entry.cpp \
$ADAPTER/src/framework/app-bridge/package-manager/jni/apk_isolated_facts.cpp \
$ADAPTER/src/framework/app-bridge/package-manager/jni/apk_sha256.cpp \
$ADAPTER/src/framework/app-bridge/package-manager/jni/apk_package_event.cpp \
$ADAPTER/src/framework/app-bridge/core/jni/oh_adapter_log_gate.cpp"
# apk_package_event.cpp (2026-09-16): publishes adapter.event.PACKAGE_* over
# CES from inside BMS -- the PMS "announce the change" duty that a normal app
# process cannot perform (BMS's own usual.event.PACKAGE_* are system-subscriber
# only).  Needs the CES inner_api face (INC) and libcesfwk_innerkits.z /
# libwant.z (LIBS), both already mapped in the foundation process.
# oh_adapter_log_gate.cpp: the T-7 log switch gate (debug_bridge_design_v3),
# so "hilog -b <level> -T Adapter_Native" also governs the installer's lines
# inside the OH installs process.  Reads OH parameters through the real
# libbegetutil.z already on the link line; needs param/sys_param.h (INC below).

# OH device libz.so / libshared_libz.z.so do NOT export minizip unz*/zip* APIs.
# libapk_installer.so calls:
#   unzOpen/unzGoToFirstFile/unzReadCurrentFile  (read APK + read template)
#   zipOpen/zipOpenNewFileInZip/zipWriteInFileInZip/zipClose  (write resources HAP)
# Compile minizip's unzip.c + zip.c + ioapi.c into libapk_installer.so directly.
MINIZIP_C="$OH/third_party/zlib/contrib/minizip/unzip.c \
$OH/third_party/zlib/contrib/minizip/zip.c \
$OH/third_party/zlib/contrib/minizip/ioapi.c"

# Compile
# A private directory per run (build/inner/private_tmp.sh: removed on success, kept and reported on failure): the
# fixed /tmp/apk_installer_build this replaced was rm -rf'd by every run, including another user's concurrent build.
source "$(dirname "${BASH_SOURCE[0]}")/../private_tmp.sh" || { echo "ERROR: build/inner/private_tmp.sh not found"; exit 1; }
private_tmp_make apk_installer_build TMP || exit 1
ok=0; fl=0
for src in $SRCS; do
    name=$(basename $src .cpp)
    echo -n "  Compiling $name... "
    if $CXX $CFLAGS $INC -c -o "$TMP/$name.o" $src 2>"$TMP/$name.err"; then
        echo "OK"
        ok=$((ok+1))
    else
        echo "FAIL"
        head -5 "$TMP/$name.err" | sed 's/^/    /'
        fl=$((fl+1))
    fi
done

# Compile minizip C sources (unzip.c, ioapi.c) — symbols not in OH device libz.
CC=$(echo $CXX | sed 's/clang++/clang/')
CFLAGS_C="--target=aarch64-linux-ohos -march=armv8-a --sysroot=$MUSL -I$SR/include/aarch64-linux-ohos \
-D__MUSL__ -fPIC -O2 -D__OHOS__ -DUSE_FILE32API \
-I$OH/third_party/zlib -I$OH/third_party/zlib/contrib/minizip \
-Wno-implicit-function-declaration -Wno-error"
for src in $MINIZIP_C; do
    name=$(basename $src .c)
    echo -n "  Compiling $name (C, minizip)... "
    if $CC $CFLAGS_C -c -o "$TMP/${name}_minizip.o" $src 2>"$TMP/${name}_minizip.err"; then
        echo "OK"
        ok=$((ok+1))
    else
        echo "FAIL"
        head -5 "$TMP/${name}_minizip.err" | sed 's/^/    /'
        fl=$((fl+1))
    fi
done

echo ""
echo "  Compiled: $ok/$(( ok + fl ))"

if [ $fl -ne 0 ]; then
    echo "  ❌ $fl source file(s) failed to compile - refusing to link a partial library"
    exit 1
fi

# Link as shared library
echo -n "  Linking libapk_installer.so... "
OBJ=("$TMP"/*.o)   # an array: TMP (under TMPDIR) may contain spaces
# All NEEDED resolve in the OH system lib64 search paths on the device:
#   libc/libc++/libdl from /system/lib64 (musl / clang ohos runtime)
#   libutils.z.so from /system/lib64/chipset-sdk-sp
#   libhilog from /system/lib64/platformsdk
#   libcrypto_openssl.z / libssl_openssl.z from /system/lib64/platformsdk
#   libbegetutil.z from /system/lib64/chipset-sdk-sp (also in platformsdk)
# Removed (compared to pre-AXML-self-parse build): -L$AOSPLIB, -landroidfw,
# -lbase, -lcutils, -llog, RUNPATH /system/android/lib. AXML parsing now
# happens in baked-in axml_parser.{h,cpp}; ZIP parsing in baked-in minizip.
#
# NOTE: --unresolved-symbols=ignore-all means a missing -l here does NOT fail
# the link — it defers to a runtime symbol lookup failure. Always verify symbol
# closure on the produced .so rather than trusting a successful link.
# A --build-target OH build does not populate packages/phone/system/lib*; the
# .z.so land per part under out/<product>/<subsystem>/<part>/, and those are the
# only library directories searched (2026-09-14 note, arm64 since 2026-11-05).
# zlib is named by its real file (SONAME libshared_libz.z.so -- there is no
# libz.so on the device), which is also what the previous artifact's DT_NEEDED
# recorded.
OH_PART_LIB_DIRS=""
for d in commonlibrary/c_utils hiviewdfx/hilog thirdparty/openssl startup/init thirdparty/zlib \
         notification/common_event_service ability/ability_base; do
    [ -d "$OH_OUT/$d" ] && OH_PART_LIB_DIRS="$OH_PART_LIB_DIRS -L$OH_OUT/$d"
done
LIBS="-L$ML $OH_PART_LIB_DIRS \
-lc -ldl -l:libshared_libz.z.so -lutils.z \
-lhilog -lcrypto_openssl.z -lssl_openssl.z -lbegetutil.z \
-lcesfwk_innerkits.z -lwant.z \
-Wl,--unresolved-symbols=ignore-all"

# RUNPATH no longer needed (no NEEDED libs from /system/android/lib).
if $CXX --target=aarch64-linux-ohos --sysroot=$MUSL -B$ML -shared -fPIC "${OBJ[@]}" $LIBS $BUILTINS -o $O/libapk_installer.so 2>"$TMP/link.err"; then
    echo "OK"
    sz=$(ls -lh $O/libapk_installer.so | awk '{print $5}')
    echo "  ✅ libapk_installer.so: $sz"
else
    echo "FAIL"
    head -5 "$TMP/link.err" | sed 's/^/    /'
    exit 1
fi

# --- own-namespace symbol closure (acts on the NOTE above) -------------------
# Every oh_adapter:: symbol is defined by one of the sources in $SRCS, so an
# UNDEFINED one can only mean a source file was left out of that list. Because
# of --unresolved-symbols=ignore-all the link happily succeeds and ships a .so
# that dies at runtime instead. This is not hypothetical: on 2026-07-27
# so_symbol_rewriter.cpp was added to src/framework/app-bridge/package-manager/BUILD.gn — which
# this build path does NOT read — and the resulting library carried an UND
# oh_adapter::RewriteBridgedSymbols while reporting success.
echo -n "  Verifying own-namespace symbol closure... "
UNDEF_OWN=$(readelf --dyn-syms -W "$O/libapk_installer.so" 2>/dev/null \
    | awk '$1 ~ /^[0-9]+:$/ && $7 == "UND" && $8 ~ /oh_adapter/ { print $8 }' | sort -u)
if [ -n "$UNDEF_OWN" ]; then
    echo "FAIL"
    echo "  ❌ undefined oh_adapter symbols — a source file is missing from SRCS:"
    echo "$UNDEF_OWN" | sed 's/^/      /'
    exit 1
fi
echo "OK"

# --- entry point export (acts on the gap the closure check above cannot see) --
# BMS dlsym()s this exact name (base_bundle_installer.cpp install hook), so a
# library without it links fine and fails only at install time on device.
echo -n "  Verifying entry symbol oh_adapter_install_apk_with_manifest... "
# grep -c, not grep -q: with pipefail (set at the top of this script) a -q
# short-circuits and SIGPIPEs readelf, so the pipeline status becomes 141 and
# the gate fails on a perfectly good library (measured 2026-08-06).
ENTRY_N=$(readelf --dyn-syms -W "$O/libapk_installer.so" 2>/dev/null \
    | grep -c "oh_adapter_install_apk_with_manifest" || true)
if [ "${ENTRY_N:-0}" -eq 0 ]; then
    echo "FAIL"
    echo "  entry symbol missing - the BMS dlopen hook would report it unavailable"
    exit 1
fi
echo "OK"
if ! readelf --dyn-syms -W "$O/libapk_installer.so" > "$TMP/page-symbols"; then
    echo "FAIL: unable to read PAGE installer exports"
    exit 1
fi
for entry_symbol in oh_adapter_install_apk_page_manifest oh_adapter_probe_page_apk \
    oh_adapter_lock_page_generation_for_replacement; do
    if ! awk -v symbol="$entry_symbol" '$5 == "GLOBAL" && $6 == "DEFAULT" && $7 != "UND" && $8 == symbol { found=1 }
        END { exit !found }' "$TMP/page-symbols"; then
        echo "FAIL: PAGE entry symbol missing: $entry_symbol"
        exit 1
    fi
done
# GMS part A: libbms dlsym()s oh_adapter_apk_isolated_facts for isolatedSplits sets (apk_isolated_facts.h); without
# it libbms refuses such sets as a libbms / libapk_installer pair mismatch when the support switch is on.
echo -n "  Verifying entry symbol oh_adapter_apk_isolated_facts... "
FACTS_N=$(readelf --dyn-syms -W "$O/libapk_installer.so" 2>/dev/null \
    | grep -c "oh_adapter_apk_isolated_facts" || true)
if [ "${FACTS_N:-0}" -eq 0 ]; then
    echo "FAIL"
    exit 1
fi
echo "OK"

echo ""
ls -lh $O/libapk_installer.so 2>/dev/null

echo -n "  Verifying entry symbol oh_adapter_bind_apk_read_views... "
if ! readelf --dyn-syms --wide "$O/libapk_installer.so" | awk '$7 != "UND" && $8 == "oh_adapter_bind_apk_read_views" { found=1 } END { exit !found }'; then
    echo "MISSING"
    exit 1
fi
echo "OK"

echo -n "  Verifying entry symbol oh_adapter_apk_sha256... "
if ! readelf --dyn-syms --wide "$O/libapk_installer.so" | awk '$7 != "UND" && $8 == "oh_adapter_apk_sha256" { found=1 } END { exit !found }'; then
    echo "missing"
    exit 1
fi
echo "OK"

echo -n "  Verifying entry symbol oh_adapter_dir_has_provider_authority... "
if ! readelf --dyn-syms --wide "$O/libapk_installer.so" | awk '$7 != "UND" && $8 == "oh_adapter_dir_has_provider_authority" { found=1 } END { exit !found }'; then
    echo "missing"
    exit 1
fi
echo "OK"
