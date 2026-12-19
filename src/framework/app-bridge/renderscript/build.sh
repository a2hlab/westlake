#!/usr/bin/env bash
# RC-69: Build CPU RenderScript JNI runtime (librs_jni.so) and LLVM compiler-rt (libcompiler_rt.so)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OUT_DIR="${1:-$SCRIPT_DIR/out}"

NDK_ROOT="${ANDROID_NDK_ROOT:-${ANDROID_NDK_HOME:-$HOME/android-sdk/ndk/25.2.9519653}}"
if [ -n "${NDK_HOST_TAG:-}" ]; then
    HOST_TAG="$NDK_HOST_TAG"
else
    case "$(uname -s)" in
        Darwin) HOST_TAG="darwin-x86_64" ;;
        *)      HOST_TAG="linux-x86_64" ;;
    esac
fi

CC="$NDK_ROOT/toolchains/llvm/prebuilt/$HOST_TAG/bin/aarch64-linux-android33-clang"
if [ ! -x "$CC" ]; then
    echo "error: Android NDK compiler not found or not executable: $CC" >&2
    exit 1
fi

RT_A="$(find "$NDK_ROOT" -name "libclang_rt.builtins-aarch64-android.a" 2>/dev/null | head -n 1 || true)"
if [ -z "$RT_A" ] || [ ! -f "$RT_A" ]; then
    echo "error: libclang_rt.builtins-aarch64-android.a not found under $NDK_ROOT" >&2
    exit 1
fi

mkdir -p "$OUT_DIR"

"$CC" -std=c11 -O2 -Wall -Wextra -Werror -fPIC -shared \
  -Wl,-soname,librs_jni.so \
  "$SCRIPT_DIR/rs_jni_cpu.c" \
  -ljnigraphics -llog -lm \
  -o "$OUT_DIR/librs_jni.so"

"$CC" -shared -Wl,-soname,libcompiler_rt.so \
  -Wl,--whole-archive "$RT_A" -Wl,--no-whole-archive \
  -o "$OUT_DIR/libcompiler_rt.so"

if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$OUT_DIR/librs_jni.so" "$OUT_DIR/libcompiler_rt.so"
elif command -v shasum >/dev/null 2>&1; then
    shasum -a 256 "$OUT_DIR/librs_jni.so" "$OUT_DIR/libcompiler_rt.so"
fi
