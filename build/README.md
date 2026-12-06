# Westlake v2 Build Guide

All build scripts live in `build/` and run on a **Linux x86_64** cross-compile host with both an OpenHarmony 7.0 source tree (`OH_ROOT`) and an AOSP 17 (`android-17.0.0_r1`) source tree (`AOSP_ROOT`).

## 1. Environment Configuration

`build/config.sh` defines defaults that can be overridden via environment variables:

```bash
export ADAPTER_ROOT="$(pwd)"             # auto-detected by build/config.sh
export OH_ROOT="$HOME/oh"                # OpenHarmony 7.0 source tree
export AOSP_ROOT="$HOME/aosp"            # AOSP 17.0.0_r1 source tree
export OH_PRODUCT_NAME="wukong100"       # OH 7.0 --product-name (e.g. wukong100, rk3568, fajita)
export PATCHELF="$(command -v patchelf)" # optional; auto-detected via ~/.local/bin, PATH, /usr/bin
```

Install `patchelf` (`pip3 install --user patchelf` or `apt install patchelf`) before building `dex2oat`, `debuggerd`, or `zygote-x`.

## 2. Applying Upstream Patches

Patches are applied automatically by the top-level build scripts, or can be restored cleanly after syncing upstream trees with:

```bash
bash build/restore_after_sync.sh
```

## 3. Canonical Build Order

### 3.1 Steps

1. `build/build_aosp_lib.sh --group=bionic` -> `out/aosp_lib/bionic` (`linker64`, `libc`/`libm`/`libdl`/`libc++`, and arm64 `crtbegin_so`/`crtend_so` required by `oh-kit`).
2. `build/build_aosp_lib.sh --group=base` -> `out/aosp_lib/base` (`libselinux` linked by `oh-kit/appsec`).
3. `build/build_aosp_lib.sh --group=core` -> `out/aosp_lib/core` (`liblog` used by `oh-kit/hilog`).
4. `build/build_dex2oat.sh --target=host` -> `out/host-tools/dex2oat64` (required by step 12).
5. `build/build_dex2oat.sh --target=device` -> `out/aosp_lib/art/{dex2oat64,profman,dexoptanalyzer}` (requires `patchelf`; also produces arm64 executable CRTs needed by step 7).
6. `build/build_debuggerd.sh` -> `out/aosp_lib/debuggerd/crash_dump64` (requires `patchelf`).
7. `build/build_oh_kit.sh` -> `out/oh-kit/liboh_kit_*.so` + selftest binary (35 OH 7.0 native client libraries built against Bionic).
8. `build/build_zygote_x.sh` -> `out/zygote-x/zygote` (persistent Bionic zygote daemon; requires `liboh_kit_appsec.so` and `patchelf`).
9. `build/build_aosp_lib.sh --group=all` -> `out/aosp_lib/<group>/` (complete arm64 AOSP 17 native library closure for zygote & apps).
10. `build/build_aosp_fwk.sh` -> `out/aosp_fwk/` + `out/app-bridge/oh-adapter-framework.jar` (AOSP 17 BCP/mainline/framework jars, resources, compat configs, otacerts).
11. `build/build_adapter.sh --target=liboh_adapter_bridge.so` -> `out/app-bridge/liboh_adapter_bridge.so` (native JNI bridge linking `oh-kit`).
12. `build/build_boot_image.sh` -> `out/boot-image/` (precompiled ART boot image `boot.art` / `boot.oat` / `boot.vdex`).
13. `build/build_gpu_shim.sh` -> `out/gpu-shim/` (Bionic↔musl GPU driver isolation island, `libmc`, `egl-glue`, `gpu_ns_probe`, `mapper.oh.so`).
14. `build/inner/aosp_lib/compile_webview.sh --build-apk` -> `out/app/webview.apk` (optional WebView provider APK).
15. `build/build_ohos_service.sh` -> `out/oh-service/` + `out/app-bridge/libapk_installer.so` (patched OH 7.0 services, SELinux policy, sandbox config).
16. `build/build_deploy_config.sh` -> `out/config/` (run `bash build/build_deploy_config.sh --init-lock` once per fresh checkout).
17. `build/build_aot.sh` (optional) — offline AOT precompilation per APK after step 12.

## 4. Pre-Deploy Verification

Run symbol closure verification against the collected `out/` tree before deploying to a device:

```bash
bash build/verify_symbol_closure.sh
```

To inspect the ordered build steps programmatically:

```bash
bash build/inner/print_build_order.sh
```
