# Westlake v2 — Android 17 (AOSP 17) Compatibility Runtime on OpenHarmony 7.0

Westlake v2 is an open-source (Apache-2.0) compatibility layer that runs unmodified Android APKs natively on **OpenHarmony 7.0** using **AOSP 17 (API 37)** in a pure **Bionic** process architecture with a persistent memory-sharing **`zygote`** daemon.

> **Looking for legacy v1 (AOSP 15 / OpenHarmony 6.1)?**  
> The previous AOSP 15 / OH 6.1 direct-exec implementation is preserved permanently on the [`legacy/aosp15-oh61`](https://github.com/a2hlab/westlake/tree/legacy/aosp15-oh61) branch.

---

## Architecture Overview (Westlake v2 / Direction-2)

Westlake v2 adopts a pure-Bionic Android process model bridged directly to patched OpenHarmony 7.0 system services:

```
┌─────────────────────────────────────────────────────────────────────────┐
│                    OpenHarmony 7.0 Host (musl libc)                     │
│  AppMgr / AbilityMgr / BMS / WindowManager / RenderService / Audio /    │
│  AVCodec / MMI / DataShare / NetConn / WorkScheduler / SELinux          │
│         ▲  OH Binder IPC (/dev/binder) + Surface/NativeWindow           │
├─────────┼───────────────────────────────────────────────────────────────┤
│         │  src/framework/oh-kit/ (35 OH 7.0 clients built on Bionic)    │
│         ▼                                                               │
│  ┌──────────────────────────────────────────────────────────────────┐   │
│  │  Persistent Bionic zygote (src/framework/zygote-x/)              │   │
│  │  • Preloads AOSP 17 ART boot image (boot.art) & framework BCP    │   │
│  │  • Forks Android app processes with copy-on-write (COW) memory   │   │
│  │  • Applies Android UID/GID, SELinux domain, and seccomp-bpf      │   │
│  └──────────────────────────┬───────────────────────────────────────┘   │
│                             │ fork() + specializeAppProcess()           │
│                             ▼                                           │
│  ┌──────────────────────────────────────────────────────────────────┐   │
│  │  Android App Process (AOSP 17 / API 37, Bionic linker64 + ART)   │   │
│  │  • AOSP 17 Framework + app-bridge (Java + JNI → oh-kit)          │   │
│  │  • Bionic ↔ musl GPU EGL/Vulkan shim (src/framework/gpu-mali/)   │   │
│  │  • Native NDK / JNI / Surface / Audio / MediaCodec / RenderScript│   │
│  └──────────────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────────┘
```

### Key Capabilities

- **Persistent Bionic `zygote-x` ([`src/framework/zygote-x/`](src/framework/zygote-x/))**: Preloads ART `boot.art`, framework bytecode, and shared native libraries once at boot, then forks Android app processes with copy-on-write (COW) page sharing, per-app sandbox isolation, seccomp-bpf parity, and OH 7.0 `AppMgr` integration.
- **OH 7.0 Native Client Stack ([`src/framework/oh-kit/`](src/framework/oh-kit/))**: 35 OpenHarmony 7.0 client libraries compiled against Android Bionic (`ipc`, `samgr`, `ability`, `bms`, `wm`, `rs`, `surface`, `vsync`, `mmi`, `imf`, `audio_policy`, `audio_renderer`, `avcodec`, `camera`, `datashare`, `netconn`, `power`, `thermal`, `accesstoken`, `workschedclient`, etc.).
- **AOSP 17 Framework & JNI Bridge ([`src/framework/app-bridge/`](src/framework/app-bridge/))**: Bridges Android Activity/Window/Surface/Input/Audio/Media/Package/Account/Connectivity/JobScheduler/KeyStore/RenderScript APIs onto OH 7.0 services, including:
  - `NATIVE_WINDOW_SET_BUFFERS_USER_DIMENSIONS` (`ANativeWindow_setBuffersGeometry`) & `SurfaceControl.nativeSetCrop` geometry bridging
  - Decoupled 20 ms `AudioTrack` cblk metronome with asynchronous OH audio sink writes
  - Standalone pure-C11 CPU RenderScript JNI runtime (`src/framework/app-bridge/renderscript/`)
  - Bind-time `ContentProvider` authority deduplication
  - Bounded negative cache for OH `WorkScheduler` IPC mirror rejections
- **Bionic ↔ musl GPU Shim ([`src/framework/gpu-mali/`](src/framework/gpu-mali/))**: Isolates host musl GLES/EGL/Vulkan drivers (Mali and Qualcomm Adreno/Freedreno, including Adreno 650 `FD_MESA_DEBUG=notile` stability guard) behind a Bionic-safe `egl-glue` boundary.
- **Patched OH 7.0 & AOSP 17 Patch Sets ([`src/ohos_patches/`](src/ohos_patches/), [`src/aosp_patches/`](src/aosp_patches/))**: Declarative `.patch` sets for OpenHarmony 7.0 (`ability_runtime`, `bundle_framework`, `appspawn`, `init`, `selinux_adapter`, `access_token`, `os_account`, `relational_store`, etc.) and AOSP 17 (`bionic`, `art`, `frameworks/base`, `frameworks/native`, `frameworks/av`, `system/core`, `libcore`).

---

## Repository Layout

| Directory | Purpose |
|---|---|
| `src/framework/zygote-x/` | Persistent Bionic `zygote` daemon, init `.cfg`, linker `ld.config.txt`, seccomp, bootstrap |
| `src/framework/oh-kit/` | OpenHarmony 7.0 native client libraries built for Bionic |
| `src/framework/app-bridge/` | Java + JNI adapters bridging AOSP 17 framework APIs to OH 7.0 |
| `src/framework/gpu-mali/` | Bionic↔musl GPU driver isolation island (`egl-glue`, `libmc`, gralloc mapper) |
| `src/framework/aosp-stubs/` | Stub libraries and AOSP compatibility shims |
| `src/framework/assets/` | Runtime `/system/android/etc/` configs (`build.prop`, permissions, public libraries) |
| `src/ohos_patches/` | Patches against OpenHarmony 7.0 system services and SELinux policy |
| `src/aosp_patches/` | Patches against AOSP 17 (`android-17.0.0_r1`) |
| `src/app_studio/` | Pure Android probe & test fixture apps |
| `build/` | Portable Linux x86_64 cross-compile scripts & AOSP product config ([`build/README.md`](build/README.md)) |
| `deploy/` | Device deployment manifests and row-push helpers ([`deploy/README.md`](deploy/README.md)) |
| `tool/tests/` | Standalone host C/C++/Java unit & mutation test suites |

---

## Prerequisites

- **Host OS**: Linux x86_64 with `bash >= 4`, `python3 >= 3.10`, `gcc`/`g++` (C11/C++17), `patchelf` (`pip3 install --user patchelf` or `apt install patchelf`), JDK 21 (for Java host tests & AOSP framework build).
- **OpenHarmony 7.0 source tree** (`OH_ROOT`, default `~/oh`): OpenHarmony 7.0 (e.g., `7.0.0.39` or target board manifest such as [`a2hlab/westlake-oneplus`](https://github.com/a2hlab/westlake-oneplus)).
- **AOSP 17 source tree** (`AOSP_ROOT`, default `~/aosp`): `android-17.0.0_r1`.

Configure environment variables before building:

```bash
export OH_ROOT=/path/to/openharmony-7.0
export AOSP_ROOT=/path/to/aosp-17
export OH_PRODUCT_NAME=rk3568   # or target OH 7.0 product name (e.g. wukong100, fajita)
```

---

## Building Westlake v2

See [`build/README.md`](build/README.md) for the complete 17-step build sequence, target flags, and pre-deploy symbol closure checks. At a high level:

1. Build Bionic + base + core AOSP native libraries (`build/build_aosp_lib.sh --group=bionic|base|core`)
2. Build host & device `dex2oat64` and `crash_dump64` (`build/build_dex2oat.sh`, `build/build_debuggerd.sh`)
3. Build the 35 Bionic OH 7.0 client libraries (`build/build_oh_kit.sh`)
4. Build persistent Bionic `zygote` (`build/build_zygote_x.sh`)
5. Build remaining AOSP 17 native libraries, framework JARs, `app-bridge`, ART boot image, GPU shim, and patched OH 7.0 services (`build/build_aosp_lib.sh --group=all`, `build/build_aosp_fwk.sh`, `build/build_adapter.sh`, `build/build_boot_image.sh`, `build/build_gpu_shim.sh`, `build/build_ohos_service.sh`, `build/build_deploy_config.sh`)
6. Run `bash build/verify_symbol_closure.sh` to verify zero unresolved symbols before deployment.

---

## Running Host Unit & Mutation Tests

Westlake v2 ships with standalone host C/C++/Java unit and mutation tests under `tool/tests/` (no physical board required):

```bash
# Run a specific host test with mutation self-test
PATH=/usr/bin:/bin python3 tool/tests/host_anw_user_dimensions_test.py --selftest-mutations --require-cxx
PATH=/usr/bin:/bin python3 tool/tests/host_audio_metronome_test.py --selftest-mutations
PATH=/usr/bin:/bin python3 tool/tests/host_rc74_adreno650_quirk_test.py --selftest-mutations
PATH=/usr/bin:/bin python3 tool/tests/host_rs_jni_cpu_test.py --selftest-mutations

# Run the standalone public host test runner
PATH=/usr/bin:/bin python3 tool/tests/run_public_host_tests.py
```

---

## Companion Public Repositories

- **[`a2hlab/westlake-oneplus`](https://github.com/a2hlab/westlake-oneplus)**: OpenHarmony 7.0 board bring-up and synchronized OH 7.0 patch sets for OnePlus 6 / 6T / 8T devices.
- **[`a2hlab/westlake-harness`](https://github.com/a2hlab/westlake-harness)**: Automated device verification harness, GPU/audio/WMS/media contract suites, and app compatibility tooling.

---

## License

Apache License 2.0 — see [`LICENSE`](LICENSE).
