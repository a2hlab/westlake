#!/bin/bash
# ============================================================================
# build_aosp_lib.sh — AOSP native build entry + engine (Direction 2: Soong)
# ============================================================================
#
# Direction 2 (2026-08-04): AOSP native libraries are built by AOSP's own
# Soong build system so every compile flag is exactly AOSP-native.
# Design: doc/design/aosp_lib_adapter_design_v3.html/§3.2.
#
# Structure (engine merged INTO this entry per user decision 2026-08-04;
# the interim inner/soong_build_arm32.sh and inner/soong_common.sh are both
# retired — this file is the single home of group lists AND the engine):
#   build_aosp_lib.sh            — group lists + dispatch + engine
#     └ inner/compile_<group>.sh — per-group repo-project preflight ONLY
#       (run with --preflight-only before the engine; they never build)
#
# The musl cross-compile chain it replaced (build_aosp_lib_musl.sh and its inner
# cross_compile_arm32.sh) NO LONGER EXISTS — verified 2026-08-04 on both the dev
# machine and ECS. Earlier wording here promised it was "frozen, unmodified" at
# that path, which would have sent anyone looking for the musl-route fallback to a file
# that is not there. Recover it from git history if it is ever needed.
#
# Run location: Linux x86_64 cross-compile host (requires OH_ROOT and AOSP_ROOT).
# Output: <checkout>/out/aosp_lib/<group>/  (COLLECT_ROOT overrides the parent; 32-bit .so + bionic linker)
#
# Usage:
#   bash build_aosp_lib.sh --group=bionic|core|base|art|graphics|crypto|runtime|spawn|ndk|webview|httpengine|rs|all
#   bash build_aosp_lib.sh --group=bionic --modules="libc"  # explicit modules
#                                                # (group picks the preflight)
#   bash build_aosp_lib.sh --dry-run | -jN | --no-collect
#   bash build_aosp_lib.sh --group=rs|all --list-modules  # read-only module selection
# ============================================================================

set -e
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

# Authorize calls into inner/ (helpers refuse direct invocation)
export BUILD_INNER_INVOKED=1

# ----------------------------------------------------------------------------
# Module groups — Soong module names (NOT .so file names). Design §2.1.
# bionic is build-verified (2026-08-04); other groups gate on their stage.
# ----------------------------------------------------------------------------
# libstdc++ is AOSP's small compat library (operator new/delete, __cxa_guard_*,
# __cxa_pure_virtual — defined at bionic/libc/Android.bp:2070, installs to
# system/lib/ so map_artifact's default branch is correct).  It is NOT optional:
# real-world APKs ship .so files with DT_NEEDED libstdc++.so.  Measured
# 2026-08-11 on Toutiao 17.6.0 — 16 of its 153 armeabi-v7a libs need it,
# including the Mirage shell chain (libnslinker/libdexvmp/libnsclear) that loads
# from Application.attachBaseContext, i.e. the earliest native path there is.
# Absent, dlopen fails on the DT_NEEDED entry itself: no Fatal signal, just
# "Unable to instantiate application" and a clean process exit.
GROUP_BIONIC=(linker libc libm libdl libc++ libstdc++)

GROUP_CORE=(libbase libcutils libutils liblog libziparchive libexpat
            libtinyxml2 liblz4 libsqlite libunwindstack)
# NOTE liblog: since 2026-08-05 the built liblog.so IS deployed — it carries
# the impersonating hilog transport (src/aosp_patches/system/logging/liblog/
# oh_hilog_transport.cpp, applied by apply_bionic_runtime_patches below) and
# is the Bionic world's log gate (design §2.2, [D] §3.2.2, R3 early delivery).

# base = AOSP libraries that oh-kit LINKS AGAINST and that do not themselves
# depend on oh-kit (2026-11-04, user decision).  Split out of spawn to break the
# appsec <-> spawn cycle: compile_oh_kit_appsec.sh links libselinux and the
# native_image manifest links libEGL/libGLESv2, while spawn's libwilhelm and
# libstagefright_http_support link libandroid_runtime, which links
# liboh_kit_appsec.  Measured over the 64-bit DT_NEEDED closure of all 173 former
# spawn members: only those two reach libandroid_runtime.  Build order:
# base -> build_oh_kit.sh -> runtime -> spawn / ndk.
# Fresh-tree bootstrap (2026-11-05, source-verified, not yet replayed on a
# clean tree): the zygote-x child-specialization Android.bp patch (liboh_kit_appsec prebuilt) is applied
# only by apply_zygote_x_patches, which returns BEFORE applying any patch while
# out/oh-kit/liboh_kit_appsec.so is missing; restore_after_sync.sh only warns
# on that, and the base group skips the step.  So a fresh tree runs:
# restore (child-spec patch skipped) -> base -> build_oh_kit.sh -> runtime / spawn / ndk
# (the patch lands, now that appsec exists).  (Report R-042 / note of 2026-11-05.)
GROUP_BASE=(libselinux libEGL libGLESv2)

# libelffile is NOT here: at r1 it is a static library (no .so install; its
# code lives inside libart/dex2oat) — the musl-era libelffile.so was an
# artifact of the hand-rolled chain.  libartpalette-system IS here: the
# platform libartpalette dlopens it at runtime (runtime_libs edge), so the
# device needs the real .so (defined in system/libartpalette, fetched
# 2026-08-04).
# AOSP 17 (R-038): libart-compiler is an art_cc_library_static now
# (art/compiler/Android.bp) and jit.cc calls jit_create() directly -- the JIT
# compiler is linked into libart, there is no libart-compiler.so to ship.
GROUP_ART=(libart libartbase libdexfile libprofile
           libsigchain libnativehelper libnativeloader libnativebridge
           libartpalette libartpalette-system libopenjdk libopenjdkjvm
           libjavacore libandroidio
           # libicu_jni: dlopen'd BY NAME at runtime from Runtime::InitNativeMethods
           # (art/runtime/runtime.cc:2271 LoadNativeLibrary), so it never appears in
           # any DT_NEEDED graph and verify_symbol_closure.sh cannot see it.  Missing
           # it aborts VM creation — measured 2026-08-05, and only visible once the
           # ART log channel was bridged to hilog.  Defined in
           # external/icu/android_icu4j/libcore_bridge/src/native/Android.bp:29.
           libicu_jni)

GROUP_GRAPHICS=(libhwui libandroidfw libminikin libft2 libharfbuzz_ng
                libpng libjpeg libicuuc libicui18n)

GROUP_CRYPTO=(libcrypto libssl libjavacrypto)

# libandroid_runtime is its own group: its repo-project prerequisites are twice
# graphics' and dominated by projects nothing else needs (impl stage 4.2).
GROUP_RUNTIME=(libandroid_runtime)

# spawn = transitive DT_NEEDED closure of out/zygote-x/zygote MINUS what the
# groups above already collect (BFS over readelf -d, measured 2026-08-05;
# zygote_x_design_v3.html).  app_process's own shared_libs pull libbinder /
# libhidlbase / libwilhelm, and libwilhelm + libandroid_runtime drag in the
# media/gui/EGL chain.  Z1 only needs these PRESENT for the Bionic linker to
# complete the load; the GPU/media members are superseded by OH integration in
# stages 4-5.  ~25 MB total.  Built via --intermediates (many members have no
# platform install path); stub variants are rejected by resolve_intermediate.
# AOSP 17 (R-038): removed upstream (no Android.bp definition left) and so
# dropped here: android.hardware.configstore-utils, android.hardware.configstore@1.0,
# android.hardware.configstore@1.1, android.hardware.memtrack@1.0, libheif,
# mediametricsservice-aidl-cpp, libnblog.
# 2026-11-04: libselinux / libEGL / libGLESv2 moved to GROUP_BASE (see there).
# AOSP 17 closure (R-041, 2026-11-04): readelf DT_NEEDED BFS over the AOSP 17
# outputs from zygote-x's NEEDED + libandroid_runtime / libandroid /
# libjnigraphics / libart / libwebviewchromium_loader (~/tmp/closure_20261104.txt)
# found 61 needed libraries no group collected (block at the end of this list)
# and 5 members superseded by newer interface versions, now dropped:
# android.hardware.drm-V1-ndk, android.hardware.graphics.common-V4-ndk,
# android.hardware.graphics.composer3-V2-ndk, android.hardware.media.bufferpool2-V1-ndk,
# android.media.audio.common.types-V2-cpp.
# 2026-11-05 (re-audit, build debug report R-053): six members kept in
# R-041 for this re-audit are dropped -- libstagefright_omx, libPlatformProperties,
# libandroid_net, libcgrouprc, libion, libvintf.  In the whole Bionic-world set
# (out/aosp_lib, out/oh-kit, zygote, libGLES_mali.so, the bridge NEEDED list) no
# file lists any of them in DT_NEEDED and none carries its exact name as a
# string (no dlopen-by-name user); libstagefright_omx also dragged in the
# unbuilt aconfig_libgui_flags_c_lib.  Re-add with evidence if a consumer appears.
GROUP_SPAWN=(
    android.hardware.camera.common@1.0 android.hardware.camera.device@3.2
    android.hardware.cas.native@1.0 android.hardware.cas@1.0
    android.hardware.common-V2-ndk android.hardware.common.fmq-V1-ndk
    android.hardware.drm@1.0 android.hardware.drm@1.1 android.hardware.drm@1.2
    android.hardware.drm@1.3 android.hardware.drm@1.4
    android.hardware.graphics.allocator-V2-ndk
    android.hardware.graphics.allocator@2.0
    android.hardware.graphics.allocator@3.0
    android.hardware.graphics.allocator@4.0
    android.hardware.graphics.bufferqueue@1.0
    android.hardware.graphics.bufferqueue@2.0
    android.hardware.graphics.common@1.0 android.hardware.graphics.common@1.1
    android.hardware.graphics.common@1.2
    android.hardware.graphics.mapper@2.0 android.hardware.graphics.mapper@2.1
    android.hardware.graphics.mapper@3.0 android.hardware.graphics.mapper@4.0
    android.hardware.media.bufferpool@2.0 android.hardware.media.c2@1.0
    android.hardware.media.c2@1.1 android.hardware.media.c2@1.2
    android.hardware.media.omx@1.0 android.hardware.media@1.0
    android.hardware.memtrack-V1-ndk
    android.hidl.allocator@1.0 android.hidl.memory.token@1.0
    android.hidl.memory@1.0 android.hidl.safe_union@1.0 android.hidl.token@1.0
    android.hidl.token@1.0-utils
    android.system.suspend-V1-ndk audioclient-types-aidl-cpp
    audioflinger-aidl-cpp audiopolicy-aidl-cpp audiopolicy-types-aidl-cpp
    av-types-aidl-cpp capture_state_listener-aidl-cpp effect-aidl-cpp
    framework-permission-aidl-cpp heapprofd_client_api
    lib-platform-compat-native-api libETC1 libGLESv1_CM
    libGLESv3 libSurfaceFlingerProp
    libandroid_runtime_lazy libandroidicu libappfuse
    libaudio_aidl_conversion_common_cpp libaudioclient
    libaudioclient_aidl_conversion libaudiofoundation libaudiomanager
    libaudiopolicy libaudioutils libbattery libbinder libbinder_ndk libbpf_bcc
    libbpf_minimal libcamera_client libcamera_metadata libcodec2
    libcodec2_client libcodec2_hidl_client@1.0 libcodec2_hidl_client@1.1
    libcodec2_hidl_client@1.2 libcodec2_vndk libdataloader libdatasource
    libdebuggerd_client libdl_android libdmabufheap libdng_sdk libfmq
    libgralloctypes libgraphicsenv libgui libhardware libhardware_legacy
    libhidlallocatorutils libhidlbase libhidlmemory libicu libimage_io
    libimg_utils libincfs libinput libjpegdecoder libjpegencoder liblzma
    libmedia libmedia_codeclist libmedia_helper libmedia_jni_utils libmedia_omx
    libmedia_omx_client libmediadrm libmediadrmmetrics_lite libmediametrics
    libmediandk libmediandk_utils libmediautils libmeminfo libmemtrack
    libmemunreachable libnativebridge_lazy libnativedisplay
    libnativeloader_lazy libnativewindow libnetd_client libnetdutils
    libpackagelistparser libpcre2 libpdfium libpermission libpiex
    libprocessgroup libprocinfo libprotobuf-cpp-lite libsensor
    libsfplugin_ccodec libsfplugin_ccodec_utils libshmemcompat libshmemutil
    libspeexresampler libstagefright libstagefright_aidl_bufferpool2
    libstagefright_bufferpool@2.0.1 libstagefright_bufferqueue_helper
    libstagefright_codecbase libstagefright_foundation
    libstagefright_framecapture_utils libstagefright_http_support
    libstagefright_omx_utils libstagefright_surface_utils
    libstagefright_xmlparser libstatssocket libsync libtimeinstate
    libtombstoned_client libui libultrahdr libusbhost libvndksupport
    libvulkan libwilhelm libz packagemanager_aidl-cpp server_configurable_flags
    shared-file-region-aidl-cpp spatializer-aidl-cpp
    # --- AOSP 17 closure additions (R-041) ---
    # needed by libandroid_runtime
    android.media.audio.common.types-V5-cpp libguiflags aconfig_text_flags_c_lib
    android.database.sqlite-aconfig-cc android.media.audiopolicy-aconfig-cc
    volumegroupcallback-aidl-cpp camera_platform_flags_c_lib
    android.hardware.common.fmq-V1-cpp android.hardware.common-V2-cpp
    android.hardware.contexthub-V5-ndk chre_flags_c_lib contexthub_data_flow
    libdebugstore_cxx libbinderdebug libcore_jni_flags_c libaudiobase
    libprocessgroup_platform libprocessgroup_flags_c libcameracompatbilityinfo
    libaconfig_storage_read_api_cc libperfetto_c libtracing_perfetto
    libperfetto_framework_jni libprotolog pw_allocator
    # needed by libbinder / libart (libstatspull is the StatsD module, not
    # ART's test fake art_fake_libstatspull)
    libapexsupport libstatspull
    # needed by the gui / hwui / input / sensor / camera / EGL chain
    android.hardware.graphics.common-V7-ndk android.hardware.graphics.composer3-V5-ndk
    android.hardware.drm.common-V1-ndk libharfbuzz_subset
    aconfig_view_accessibility_flags_c_lib com.android.window.flags.window-aconfig_flags_c_lib
    libclang_rt.ubsan_standalone android.companion.virtual.virtualdevice_aidl-cpp
    lib-camera-compatibility-info-api libegl_flags
    # needed by the media / audio / codec chain
    com.android.media.audio-aconfig-cc process_info_service_aidl-cpp
    android.hardware.drm-V2-ndk libmedia_codeclist_capabilities
    mediametricsservice-aidl-V1-cpp com.android.media.audioclient-aconfig-cc
    libaaudio_internal_core libaaudio_internal_fifo libaaudio_internal_mmap
    libaaudio_internal_utils com.android.media.aaudio-aconfig-cc
    com.android.media.audioserver-aconfig-cc aaudio-aidl-cpp audio-permission-aidl-cpp
    aconfig_mediacodec_flags_c_lib media_quality_aidl_interface-cpp
    libmedia_quality_include libjxl android.hardware.media.bufferpool2-V2-ndk
    graphicbuffersource-aidl-ndk libstagefright_graphicbuffersource_aidl
    libcodec2_hal_common android.hardware.media.c2-V2-ndk libcodec2_aidl_client
)

# ndk = the public.libraries.txt contract's first-priority libraries
# (app_fwk_bionic_design_v3.html): libandroid + libjnigraphics, loaded
# unconditionally by ZygoteInit.preloadSharedLibraries (ZygoteInit.java:
# 188-196) and hard-depended on by NDK apps.  Members = net gap of the two
# roots' transitive DT_NEEDED closure (165 modules on true variants,
# 2026-08-05) against what the groups above already collect.  The power HAL
# interface members are loadable placeholders (same kind as spawn's EGL/HAL
# members; real backend belongs to the OH shim stages).  Deploy coupling:
# the 2026-05 libandroid.so->liboh_android_runtime.so alias must be removed
# before the real library lands (deploy_update.sh ndk section), and
# public.libraries.txt carries the two contract entries.
GROUP_NDK=(
    libandroid libjnigraphics libxml2 libpowermanager libactivitymanager_aidl
    android.hardware.power@1.0 android.hardware.power@1.1
    android.hardware.power@1.2 android.hardware.power@1.3
    # AOSP 17 (R-038): the power HAL has no cpp backend any more; libpowermanager
    # takes power_version + "-ndk" (android.hardware.power-ndk_export_shared,
    # power_version = android.hardware.power-V7), so V4-cpp became V7-ndk.
    # R-041: V4-ndk dropped too -- nothing in the AOSP 17 closure needs it.
    android.hardware.power-V7-ndk
    ld-android
    # 2026-08-07 device evidence: framework-connectivity.jar is the REAL AOSP
    # implementation (mainline stub un-stubbed), and NetworkUtils' static
    # initializer System.loadLibrary("framework-connectivity-jni") runs inside
    # ActivityThread.handleBindApplication:6910 (getDefaultProxy path).  With
    # the library absent the dlopen UnsatisfiedLinkError aborted
    # handleBindApplication BEFORE the Application object was created, so
    # ActivityThread.getApplication() stayed null and every launch died in
    # ConfigurationController.handleConfigurationChanged:181.  Its DT_NEEDED
    # (libandroid / liblog / libnativehelper) is already in this group.
    libframework-connectivity-jni
    # 2026-08-11: the -t half of the same pair, missed when the line above was
    # added.  framework-connectivity-t.jar's classes (android.net.TrafficStats,
    # the NetworkStats/NetworkTemplate/NetworkIdentity family, IpSecAlgorithm)
    # load it from their static initialisers, so without it their <clinit>
    # throws UnsatisfiedLinkError.  That has been invisible so far only because
    # adapter-mainline-stubs.jar sits at BCP position 8 and shadows all 18 of
    # those classes (build/inner/aosp_native_modules.txt [keep-stub] group 2) —
    # the stub loads no library, so nothing ever tried.  Shipping this library
    # is the precondition for retiring those stubs: measured 2026-08-11 the
    # device has libframework-connectivity-jni.so but no tiramisu counterpart.
    # Defined at packages/modules/Connectivity/framework-t/Sources.bp:29.
    libframework-connectivity-tiramisu-jni
    # 2026-09-16 media playback (doc/design/sub-service/media_playback_adapter_design_v3.html
    # ch7 "补库"): the three libraries Toutiao's player / the system MediaPlayer
    # fallback load by name, plus the DT_NEEDED members no group had yet
    # (libmedia_jni -> libmtp/libsonivox/libmediadrmmetrics_consumer/
    # android.hardware.tv.tuner-V2-ndk, libmtp -> libasyncio,
    # libmediadrmmetrics_consumer -> libmediadrmmetrics_full -> libprotobuf-cpp-full).
    libOpenSLES libOpenMAXAL libmedia_jni libsoundpool
    libmtp libasyncio libsonivox
    libmediadrmmetrics_consumer libmediadrmmetrics_full libprotobuf-cpp-full
    # R-041 (AOSP 17): libmedia_jni now needs tuner V3 (V2 dropped), and libmtp
    # needs android.hardware.usb.flags-aconfig-cc-lib.
    android.hardware.tv.tuner-V3-ndk android.hardware.usb.flags-aconfig-cc-lib
    # AOSP 17 closure additions (R-041): needed only by libandroid.
    android.os.flags-aconfig-cc dynamic_instrumentation_manager_aidl-cpp
    libcom.android.tethering.connectivity_native
    # 2026-11-17 WebView S1 (doc/design/sub-service/webview_adapter_design_v3.html):
    # libwebviewchromium.so has DT_NEEDED libaaudio.so, so without it the
    # provider's native library cannot load at all.  This is the real AOSP
    # libaaudio (frameworks/av/media/libaaudio/src/Android.bp), not a
    # placeholder: the two internal members the spawn group did not have yet
    # are the legacy path (AudioStreamTrack / AudioStreamRecord over
    # libaudioclient) and the builder that picks it.  The MMAP path is never
    # taken here -- media.audio_policy's getMmapPolicyInfos is an empty list,
    # so AudioStreamBuilder resolves the policy to NEVER and opens a legacy
    # stream (audio_adapter_design_v3.html 4.1 / R-3).  The remaining closure
    # (libaaudio_internal_{core,fifo,mmap,utils}, libaudioclient,
    # libaudioutils, libmedia_helper, libmediametrics, other aconfig libs) is
    # already in the spawn group, except android.media.audio-aconfig-cc (the
    # android.media.audio flag library; NEEDED by legacy and builder -- not the
    # com.android.media.audio one spawn has), found by the first build's NEEDED check.
    libaaudio libaaudio_internal_legacy libaaudio_internal_builder
    android.media.audio-aconfig-cc
    # 2026-11-20 G-AUDIOEFFECT-JNI (feasibility: evidence/copilot-audioeffect-jni-plan-20261120/
    # FEASIBILITY.md): android.media.audiofx.AudioEffect.<clinit> (AudioEffect.java:78) does
    # System.loadLibrary("audioeffect_jni").  WebRTC's AEC capability query
    # (WebRtcAudioEffects.isAcousticEchoCancelerSupported) reaches it during
    # JavaAudioDeviceModule.Builder construction, so with the library absent the
    # UnsatisfiedLinkError killed Indeed and KakaoTalk at startup, and Discord via WebRTC's
    # native RTC_CHECK.  Like libicu_jni and libframework-connectivity-jni it is loaded by name
    # only, so no DT_NEEDED closure check sees it.  Its 14 direct deps are already shipped
    # (closure 245 libraries, 0 missing; 101/101 undefined symbols resolve against r10).  The
    # effect queries reach the in-process media.audio_flinger, which answers
    # EX_UNSUPPORTED_OPERATION, so queryEffects() returns null, the same result as AOSP's own
    # no-effects-HAL path (-ENODEV).  No adapter change, no effect descriptors invented.
    libaudioeffect_jni
)

# webview = libwebviewchromium_loader, AOSP's WebView address-space/relro loader
# (frameworks/base/native/webview/loader/loader.cpp).  reserveAddressSpaceInZygote
# does System.loadLibrary("webviewchromium_loader"); without this .so present,
# sAddressSpaceReserved stays false and WebViewLibraryLoader.loadNativeLibrary
# (:217) aborts before chromium is ever touched — the detail-page WebView crash
# root cause (webview_adapter_design_v3.html, relro chapter).  It is a plain
# install-path module (system/lib/libwebviewchromium_loader.so), so it builds in
# the default m-mode — NOT --intermediates.
# libwebviewchromium_plat_support (frameworks/base/native/webview/plat_support):
# the WebView glue library deploy pushes next to the provider APK.  Under AOSP 14
# a 32-bit copy sat in out/aosp_lib/graphics/ with no script producing it; it is
# built here since 2026-11-04 (R-041 follow-up).
GROUP_WEBVIEW=(libwebviewchromium_loader libwebviewchromium_plat_support)

# httpengine (2026-11-09) = the HttpEngine (Cronet) native library and its
# private BoringSSL.  AOSP 17 ZygoteInit.preload() calls HttpEngine.preload()
# when the read-only aconfig flag android.net.http.preload_httpengine_in_zygote
# is ENABLED (build/release/aconfig/{bp2a,trunk_staging}); that does
# System.loadLibrary("httpengine") and catches only NoSuchMethodError, so a
# missing libhttpengine.so kills zygote during preload (UnsatisfiedLinkError).
# On a real device the library ships in the Tethering APEX; both modules are
# apex_available com.android.tethering only, so they build via --intermediates
# from their platform android_arm64_armv8-a_shared variant.
# stable vs tot: external/cronet/Android.bp selects the Java side with
# release_flag("RELEASE_ENABLE_TOT_CRONET"); it is unset for this product
# (soong.variables ""), so framework carries stable_cronet_java and the JNI
# library MUST be the stable one too.
# Module -> file: stable_cronet_libcrypto -> libcrypto_httpengine.so,
# stable_cronet_components_cronet_android_cronet -> libhttpengine.so
# (MODULE_STEM below).  Dependency first.
GROUP_HTTPENGINE=(stable_cronet_libcrypto stable_cronet_components_cronet_android_cronet)

# CPU RenderScript still links HIDL and loads libRS_internal and libRSDriver by name.
GROUP_RS=(librs_jni libRS android.hardware.renderscript@1.0 libutilscallstack
          libRSCacheDir libRS_internal libRSDriver libRSCpuRef libbcinfo libLLVM_android
          libblas libcompiler_rt)

GROUPS_ALL=(bionic core base art graphics crypto runtime spawn ndk webview httpengine rs)

all_groups() {
    printf '%s\n' "${GROUPS_ALL[@]}"
}

declare -A GROUP_WRAPPER=(
    [bionic]="inner/aosp_lib/compile_bionic.sh"
    [core]="inner/aosp_lib/compile_core.sh"
    [base]="inner/aosp_lib/compile_base.sh"
    [art]="inner/aosp_lib/compile_art.sh"
    [graphics]="inner/aosp_lib/compile_graphics.sh"
    [crypto]="inner/aosp_lib/compile_crypto.sh"
    [runtime]="inner/aosp_lib/compile_android_runtime.sh"
    [spawn]="inner/aosp_lib/compile_spawn.sh"
    [ndk]="inner/aosp_lib/compile_ndk.sh"
    [webview]="inner/aosp_lib/compile_webview.sh"
    [httpengine]="inner/aosp_lib/compile_httpengine.sh"
    [rs]="inner/aosp_lib/compile_spawn.sh"
)

group_modules() {
    case "$1" in
        bionic)   echo "${GROUP_BIONIC[@]}" ;;
        core)     echo "${GROUP_CORE[@]}" ;;
        base)     echo "${GROUP_BASE[@]}" ;;
        art)      echo "${GROUP_ART[@]}" ;;
        graphics) echo "${GROUP_GRAPHICS[@]}" ;;
        crypto)   echo "${GROUP_CRYPTO[@]}" ;;
        runtime)  echo "${GROUP_RUNTIME[@]}" ;;
        spawn)    echo "${GROUP_SPAWN[@]}" ;;
        ndk)      echo "${GROUP_NDK[@]}" ;;
        webview)  echo "${GROUP_WEBVIEW[@]}" ;;
        httpengine) echo "${GROUP_HTTPENGINE[@]}" ;;
        rs)       echo "${GROUP_RS[@]}" ;;
    esac
}

# ============================================================================
# Engine (merged from the retired inner/soong_common.sh, 2026-08-04)
# ============================================================================
AOSP_ROOT="${AOSP_ROOT:-$HOME/aosp}"
# engine_build cds into AOSP_ROOT and keeps joining "$AOSP_ROOT/..." afterwards,
# so a caller-relative root would resolve from the wrong directory (C793 review 6).
case "$AOSP_ROOT" in /*) ;; *) AOSP_ROOT="$PWD/$AOSP_ROOT" ;; esac
# Per-group output layout (2026-08-04, user decision): artifacts land in
# out/aosp_lib/<group>/ so each group's product set is self-evident and a
# rebuild of one group cannot silently leave another group's stale files
# mixed in.  COLLECT_ROOT is the parent; run_group appends the group name.
# Default = this checkout's out/ (T177): the old default, $HOME/adapter/out/aosp_lib, only matched a checkout
# living at ~/adapter and silently wrote outside any other one (T167, T46 clean room).
COLLECT_ROOT="${COLLECT_ROOT:-$(cd "$SCRIPT_DIR/.." && pwd)/out/aosp_lib}"
COLLECT_DIR="$COLLECT_ROOT"
LUNCH_TARGET="${LUNCH_TARGET:-oh_adapter-cp2a-userdebug}"
# Fixed product path (get_build_var costs a kati run); asserted after build.
# AOSP 17 product: PRODUCT_DEVICE := oh_adapter (build/aosp-product), arm64 only.
PRODUCT_OUT_REL="out/target/product/oh_adapter"

selog()  { echo "[aosp_lib] $*"; }
sefail() { echo "[aosp_lib] FATAL: $*" >&2; exit 1; }

# module → installed 64-bit artifact, relative to PRODUCT_OUT.  Drives BOTH
# the build (install-path ninja targets) and collect.  Path targets, not
# module names: `m <module>` expands to every variant incl. the windows
# host-cross .dll (HOST_CROSS_OS=windows), which dies on the absent mingw
# prebuilt (libwinpthread).  A path target pins exactly what we ship.
# Bionic bootstrap facts (AOSP 17, arm64-only product; paths confirmed in the
# first AOSP 17 build graph 2026-11-02): the linker installs to system/bin/bootstrap/linker64;
# libc/libm/libdl real files live in system/lib64/bootstrap/ — system/lib64/libc.so
# may be a SYMLINK into the (not mounted here) runtime apex and must not be used.
# AOSP 17 (R-038): modules of install-path groups that no longer install to
# system/lib64 (moved into an apex).  They are built and collected from their
# platform arm64 _shared intermediates variant instead (never an apex or stub
# variant), like the --intermediates groups.
INTERMEDIATE_ONLY=(libicuuc libjavacrypto)
is_intermediate_only() {
    local m
    for m in "${INTERMEDIATE_ONLY[@]}"; do [ "$m" = "$1" ] && return 0; done
    return 1
}

map_artifact() {
    case "$1" in
        linker)          echo "system/bin/bootstrap/linker64" ;;
        libc|libm|libdl) echo "system/lib64/bootstrap/$1.so" ;;
        *)               echo "system/lib64/$1.so" ;;
    esac
}

# Resolve a module to its 64-bit intermediates .so — the file Soong actually
# produces for apex-scoped modules.  ART libraries live in the ART apex, so
# they have no platform install path: `m libart` (or its install-path target)
# dies with NOT_AVAILABLE_FOR_PLATFORM no matter how much apex_available is
# patched, because the check walks the whole dependency closure.  The .so
# itself is a plain ninja output, so we target it directly.
# Variant rule (2026-08-05, spawn group): prefer the unsuffixed variant
# (…_shared/); fall back to …_shared_cfi/ — cfi-enabled modules such as
# libmedia/libstagefright have no unsuffixed variant and the cfi build IS the
# real implementation.  NEVER accept numbered or "current" variants
# (…_shared_1/, …_shared_current/): those are API stubs generated from symbol
# files (measured: the libstatssocket stub is 6.7 KB of empty functions) and
# shipping one silently breaks every caller at runtime.
# AOSP 17 (2026-11-04, R-038): Soong no longer writes out/soong/build.ninja.
# The graph is out/soong/build.<product>.ninja plus numbered shards
# (build.<product>.0..N.ninja, ~6.6 GB together), pulled in by
# out/combined-<product>.ninja.  Grepping all of it once per module would cost
# minutes per lookup, so one pass extracts every arm64 shared/shared_cfi .so
# output path into an index, rebuilt whenever any graph file is newer.
SHARED_INDEX=""
ensure_shared_index() {
    [ -n "$SHARED_INDEX" ] && return 0
    local prod="${TARGET_PRODUCT:-oh_adapter}" graph=() g
    for g in "$AOSP_ROOT/out/soong/build.${prod}.ninja" \
             "$AOSP_ROOT"/out/soong/build."${prod}".[0-9]*.ninja; do
        [ -f "$g" ] && graph+=("$g")
    done
    [ ${#graph[@]} -gt 0 ] || sefail "no Soong graph file out/soong/build.${prod}*.ninja (run an m-mode group first)"
    local idx="$AOSP_ROOT/out/soong/.adapter_arm64_shared_index"
    # The index is bound to this scanner and to the graph files it was built from
    # (C794 r223b/c 4): line 1 records the scanner id and, per graph file, its
    # name, size, inode, ctime and mtime (ns).  An index from another scanner, or
    # from graph files rewritten since (even same size with the mtime set back:
    # the ctime still moves), is rebuilt.  No hash of the 100+ MB graphs.
    local header fp first=""
    fp=$(python3 -c 'import os, sys
for p in sys.argv[1:]:
    st = os.stat(p)
    print("%s:%d:%d:%d:%d" % (os.path.basename(p), st.st_size, st.st_ino, st.st_ctime_ns, st.st_mtime_ns))' "${graph[@]}") ||
        sefail "cannot stat Soong graph files: ${graph[*]}"
    header="#adapter-index scanner=ninja-outputs-v4 ${fp//$'\n'/ }"
    local stale=0
    [ ! -s "$idx" ] || IFS= read -r first < "$idx" || first=""
    if [ ! -s "$idx" ] || [ "$first" != "$header" ]; then
        stale=1
    else
        for g in "${graph[@]}"; do
            [ "$g" -nt "$idx" ] && { stale=1; break; }
        done
    fi
    if [ "$stale" = "1" ]; then
        # R-038: this runs inside $(resolve_intermediate ...), whose stdout is
        # the result -- log to stderr, or the text becomes a build target.
        selog "indexing arm64 shared outputs from ${#graph[@]} Soong graph file(s) (one pass)" >&2
        local tmp
        tmp=$(mktemp "$idx.XXXXXX") || sefail "cannot create temporary shared index: $idx"
        # Output nodes only (C794 review 4): a .so named only on a rule's INPUT side
        # ("build out: rule in.so", a phony edge) is never a target.  Ninja syntax
        # (C794 r223b 3): an odd run of trailing "$" continues the line (the "$" and
        # the next line's leading whitespace are dropped; Soong writes "build $" and
        # one path per line); "$$", "$:" and "$ " are escapes, so the outputs end at
        # the first unescaped ":".  "|" separates explicit and implicit outputs.
        if ! (set -o pipefail
            LC_ALL=C cat -- "${graph[@]}" |
                LC_ALL=C awk '
                    function trailing(s) { return match(s, /\$+$/) ? RLENGTH : 0 }
                    {
                        line = $0
                        while (trailing(line) % 2 == 1) {
                            sub(/\$$/, "", line)
                            if ((getline nxt) <= 0) break
                            sub(/^[ \t]+/, "", nxt)
                            line = line nxt
                        }
                        if (line !~ /^build /) next
                        rest = substr(line, 7)
                        gsub(/\$\$/, "\001", rest); gsub(/\$:/, "\002", rest); gsub(/\$ /, "\003", rest)
                        ci = index(rest, ":")
                        if (ci == 0) next
                        # the rule is the first token after the ":"; a phony edge
                        # builds nothing, so its outputs are never targets
                        rule = substr(rest, ci + 1); sub(/^[ \t]+/, "", rule); sub(/[ \t].*$/, "", rule)
                        if (rule == "phony") next
                        outs = substr(rest, 1, ci - 1)
                        gsub(/\|/, " ", outs)
                        n = split(outs, a, /[ \t]+/)
                        for (i = 1; i <= n; i++) {
                            t = a[i]; gsub(/\001/, "$", t); gsub(/\002/, ":", t); gsub(/\003/, " ", t)
                            if (t != "") print t
                        }
                    }' |
                LC_ALL=C grep -xE \
                'out/soong/\.intermediates/[^ ]*/android_arm64_armv8-a_shared(_cfi)?/[^/ ]*\.so' |
                LC_ALL=C sort -u > "$tmp"
        ) || [ ! -s "$tmp" ]; then
            rm -f "$tmp"
            sefail "arm64 shared index scan failed or came out empty from: ${graph[*]}"
        fi
        if ! { printf '%s\n' "$header" && cat -- "$tmp"; } > "$tmp.h" || ! mv -f "$tmp.h" "$idx"; then
            rm -f "$tmp" "$tmp.h"
            sefail "cannot publish arm64 shared index: $idx"
        fi
        rm -f "$tmp"
        selog "index written -> $idx" >&2
    fi
    SHARED_INDEX="$idx"
}

# Modules whose output file name (stem) differs from the module name.  Every
# other module keeps the old rule (file name == module name).
declare -A BOUND_TARGET=()
declare -A MODULE_STEM=(
    [stable_cronet_components_cronet_android_cronet]=libhttpengine
    [stable_cronet_libcrypto]=libcrypto_httpengine
)

resolve_intermediate() {
    local mod="$1" hit
    local stem="${MODULE_STEM[$1]:-$1}"
    ensure_shared_index
    # Fixed-string match on "/<mod>/<variant>/<mod>.so": module names carry
    # regex metacharacters (android.hardware.drm@1.0).
    local v
    for v in android_arm64_armv8-a_shared android_arm64_armv8-a_shared_cfi; do
        hit=$(grep -m 1 -F "/${mod}/${v}/${stem}.so" "$SHARED_INDEX") ||
            [ "$?" -eq 1 ] || sefail "cannot search shared index: $SHARED_INDEX"
        # AOSP 17: some outputs carry a versioned stem, e.g.
        # libprotobuf-cpp-lite/.../libprotobuf-cpp-lite-6.33.5.so.  Collect keeps
        # that real file name: dependants' DT_NEEDED name it.  Modules with a
        # MODULE_STEM (the HttpEngine pair) ship under that exact runtime name
        # only: a versioned file would bypass the NEEDED gate (C793 review 3).
        if [ -z "$hit" ] && [ -z "${MODULE_STEM[$mod]:-}" ]; then
            hit=$(grep -m 1 -F "/${mod}/${v}/${stem}-" "$SHARED_INDEX") ||
                [ "$?" -eq 1 ] || sefail "cannot search shared index: $SHARED_INDEX"
        fi
        [ -n "$hit" ] && break
    done
    echo "$hit"
}

verify_httpengine_needed() {
    # DT_NEEDED may only name libraries shipped by the manifest or Bionic.
    # Cronet's libmediandk.so is shipped by the manifest's aosp_lib_spawn group.
    local f n needed bad=0 size sec seg_off seg_size seg_vaddr seg_memsz sec_off sec_size tab_off rows
    local phlines kind pa pb pc pd j vaddr_ok dynstr_off dynstr_size strtab strsz str_off str_ok
    local -a load_lo load_hi load_bias
    for f in "$@"; do
        [ -f "$f" ] || sefail "httpengine: $f missing"
        size=$(stat -c%s "$f") || sefail "httpengine: cannot stat $f"
        [[ "$size" =~ ^[0-9]+$ ]] || sefail "httpengine: cannot stat $f"
        # The runtime loader reads PT_DYNAMIC; GNU readelf -d reads the .dynamic
        # section when the two disagree (C793 review 4).  So: exactly one of
        # each, the same file extent, inside the file, and the -d table must
        # start there and fit in it.  No section headers is refused as well.
        phlines=$(set -o pipefail
            LC_ALL=C readelf -lW "$f" | awk '
                $1 == "DYNAMIC" { ++n; print "DYN", $2, $5, $3, $6 }
                $1 == "LOAD"    { print "LOAD", $2, $3, $5 }
                END { if (n != 1) exit 1 }'
        ) || sefail "httpengine: cannot verify ELF dynamic segment: $f"
        sec=$(set -o pipefail
            LC_ALL=C readelf -SW "$f" | awk '
                { line = $0 }
                sub(/^[[:space:]]*\[[[:space:]]*[0-9]+\][[:space:]]*/, "", line) {
                    split(line, a, /[[:space:]]+/)
                    if (a[1] == ".dynamic") { ++n; type = a[2]; off = a[4]; sz = a[5] }
                    if (a[1] == ".dynstr") { ++m; soff = a[4]; ssz = a[5] }
                }
                END { if (n != 1 || type != "DYNAMIC" || m != 1) exit 1; print off, sz, soff, ssz }'
        ) || sefail "httpengine: cannot verify ELF .dynamic section: $f"
        read -r sec_off sec_size dynstr_off dynstr_size <<< "$sec"
        [[ "$sec_off" =~ ^[[:xdigit:]]{1,15}$ && "$sec_size" =~ ^[[:xdigit:]]{1,15}$ &&
           "$dynstr_off" =~ ^[[:xdigit:]]{1,15}$ && "$dynstr_size" =~ ^[[:xdigit:]]{1,15}$ ]] ||
            sefail "httpengine: unreadable .dynamic section geometry: $f"
        sec_off=$((16#$sec_off)); sec_size=$((16#$sec_size))
        dynstr_off=$((16#$dynstr_off)); dynstr_size=$((16#$dynstr_size))
        seg_off=""; seg_size=""; seg_vaddr=""; seg_memsz=""
        load_lo=(); load_hi=(); load_bias=()
        # readelf -lW columns: Type Offset VirtAddr PhysAddr FileSiz MemSiz Flg Align.
        # PT_LOAD contributes its FILE-BACKED part only (FileSiz, not MemSiz): a
        # dynamic table in the zero-filled tail (bss) has no bytes in the file
        # (C794 r223b 1).
        while read -r kind pa pb pc pd; do
            case "$kind" in
                DYN)
                    [[ "$pa" =~ ^0x[[:xdigit:]]{1,15}$ && "$pb" =~ ^0x[[:xdigit:]]{1,15}$ &&
                       "$pc" =~ ^0x[[:xdigit:]]{1,16}$ && "$pd" =~ ^0x[[:xdigit:]]{1,16}$ ]] ||
                        sefail "httpengine: unreadable PT_DYNAMIC geometry: $f"
                    seg_off=$((16#${pa#0x})); seg_size=$((16#${pb#0x}))
                    seg_vaddr=$((16#${pc#0x})); seg_memsz=$((16#${pd#0x})) ;;
                LOAD)
                    [[ "$pa" =~ ^0x[[:xdigit:]]{1,15}$ && "$pb" =~ ^0x[[:xdigit:]]{1,16}$ &&
                       "$pc" =~ ^0x[[:xdigit:]]{1,16}$ ]] ||
                        sefail "httpengine: unreadable PT_LOAD geometry: $f"
                    load_lo+=($((16#${pb#0x})))
                    load_hi+=($((16#${pb#0x} + 16#${pc#0x})))
                    load_bias+=($((16#${pb#0x} - 16#${pa#0x}))) ;;
            esac
        done <<< "$phlines"
        [ -n "$seg_off" ] || sefail "httpengine: no PT_DYNAMIC program header: $f"
        [ "$seg_off" -gt 0 ] && [ "$seg_size" -ge 16 ] && [ $((seg_size % 16)) -eq 0 ] ||
            sefail "httpengine: bad PT_DYNAMIC extent $seg_off+$seg_size: $f"
        [ $((seg_off + seg_size)) -le "$size" ] ||
            sefail "httpengine: PT_DYNAMIC $seg_off+$seg_size runs past the end of the file ($size bytes): $f"
        [ "$seg_off" -eq "$sec_off" ] && [ "$seg_size" -eq "$sec_size" ] ||
            sefail "httpengine: dynamic segment mismatch: PT_DYNAMIC $seg_off+$seg_size, .dynamic $sec_off+$sec_size: $f"
        # Bionic reads the dynamic array at PT_DYNAMIC's p_vaddr, so [vaddr,
        # vaddr+memsz) must lie inside the file-backed part of one PT_LOAD at the
        # same (vaddr - offset) bias, else the loader uses a .dynamic the gate
        # never saw (C794 review 1, r223b 1).
        vaddr_ok=0
        for j in "${!load_lo[@]}"; do
            if [ "$seg_vaddr" -ge "${load_lo[$j]}" ] &&
               [ $((seg_vaddr + seg_memsz)) -le "${load_hi[$j]}" ] &&
               [ $((seg_vaddr - seg_off)) -eq "${load_bias[$j]}" ]; then
                vaddr_ok=1; break
            fi
        done
        [ "$vaddr_ok" -eq 1 ] ||
            sefail "httpengine: PT_DYNAMIC vaddr $seg_vaddr+$seg_memsz is not mapped by a PT_LOAD at a consistent file offset: $f"
        needed=$(set -o pipefail
            # Require a complete GNU readelf table before treating zero NEEDED rows as valid.
            # The last line is "@ <table offset> <rows>" for the extent check below.
            LC_ALL=C readelf -dW "$f" | awk '
                /^Dynamic section at offset 0x[[:xdigit:]]+ contains [1-9][0-9]* entr(y|ies):$/ {
                    if (expected) exit 1
                    expected = $7
                    offset = $5
                    next
                }
                /^[[:space:]]*Tag[[:space:]]+Type[[:space:]]+Name\/Value[[:space:]]*$/ { next }
                /^[[:space:]]*$/ { next }
                {
                    if (!expected || $1 !~ /^0x[[:xdigit:]]+$/ || $2 !~ /^\(/) exit 1
                    ++rows
                    if ($1 ~ /^0x0+$/ && $2 == "(NULL)") {
                        terminated = 1
                        next
                    }
                    if (terminated || $1 ~ /^0x0+$/ || $2 == "(NULL)") exit 1
                    ++entries
                    if ($2 == "(STRTAB)") { ++nstrtab; strtab = $3 }
                    if ($2 == "(STRSZ)") { ++nstrsz; strsz = $3 }
                    if ($1 ~ /^0x0*1$/ || $2 == "(NEEDED)") {
                        if ($1 !~ /^0x0*1$/ || $2 != "(NEEDED)" ||
                            !sub(/^[^[]*\[/, "") || !sub(/\][[:space:]]*$/, "") || !length($0)) exit 1
                        print
                    }
                }
                END {
                    if (!terminated || !entries || rows != expected || nstrtab != 1 || nstrsz != 1) exit 1
                    print "@", offset, rows, strtab, strsz
                }
            '
        ) || sefail "httpengine: cannot scan ELF dependencies: $f"
        read -r _ tab_off rows strtab strsz <<< "${needed##*$'\n'}"
        needed=$(printf '%s\n' "$needed" | sed '$d')
        [[ "$tab_off" =~ ^0x[[:xdigit:]]{1,15}$ && "$rows" =~ ^[0-9]+$ ]] &&
            [ $((16#${tab_off#0x})) -eq "$seg_off" ] && [ $((rows * 16)) -le "$seg_size" ] ||
            sefail "httpengine: dynamic segment mismatch: readelf -d table at ${tab_off:-?} (${rows:-?} rows), PT_DYNAMIC $seg_off+$seg_size: $f"
        # GNU readelf prints NEEDED names from the .dynstr SECTION; the loader uses
        # DT_STRTAB (C794 r223b 2).  So DT_STRTAB, mapped through a file-backed
        # PT_LOAD, must land on .dynstr, and DT_STRSZ must fit in it and the file.
        [[ "$strtab" =~ ^0x[[:xdigit:]]{1,16}$ && "$strsz" =~ ^[0-9]{1,15}$ ]] ||
            sefail "httpengine: unreadable DT_STRTAB/DT_STRSZ: $f"
        strtab=$((16#${strtab#0x})); str_ok=0; str_off=""
        for j in "${!load_lo[@]}"; do
            if [ "$strtab" -ge "${load_lo[$j]}" ] && [ $((strtab + strsz)) -le "${load_hi[$j]}" ]; then
                str_off=$((strtab - load_bias[j])); str_ok=1; break
            fi
        done
        [ "$str_ok" -eq 1 ] && [ "$str_off" -eq "$dynstr_off" ] && [ "$strsz" -le "$dynstr_size" ] && [ $((str_off + strsz)) -le "$size" ] ||
            sefail "httpengine: DT_STRTAB $strtab+$strsz is not the .dynstr section ($dynstr_off+$dynstr_size) through a file-backed PT_LOAD: $f"
        while IFS= read -r n; do
            case "$n" in
                ""|libandroid.so|libbinder_ndk.so|liblog.so|libz.so|libcrypto_httpengine.so|libmediandk.so|libc.so|libm.so|libdl.so) ;;
                *) selog "httpengine: $(basename "$f") needs unexpected $n"; bad=$((bad+1)) ;;
            esac
        done <<< "$needed"
    done
    [ "$bad" -eq 0 ] || sefail "httpengine NEEDED gate: $bad unexpected dependency(ies)"
}

write_bp_stamp() {
    # Atomic (C794 review 3): write a temp file in the stamp's own directory and
    # rename it into place, so a failed or partial write never truncates or
    # corrupts the existing stamp.  Returns non-zero on failure -- the caller
    # decides whether to roll back; writes nothing when the directory is absent.
    local stamp="$1" digest="$2" tmp
    [ -d "${stamp%/*}" ] || return 0
    # mv -f onto a directory would move the temp file INTO it and succeed
    # (C794 r223b 6): only a regular file (or nothing) may be replaced.
    stamp_target_ok "$stamp" || return 1
    tmp=$(mktemp "${stamp}.XXXXXX") || return 1
    if ! printf '%s\n' "$digest" > "$tmp"; then rm -f "$tmp"; return 1; fi
    mv -f "$tmp" "$stamp" || { rm -f "$tmp"; return 1; }
    return 0
}

stamp_target_ok() {
    [ ! -L "$1" ] && { [ ! -e "$1" ] || [ -f "$1" ]; }
}

# The stamp is written once, last: after every requested group (all of
# --group=all) has built, collected and pruned (C794 r223b 5/6).  engine_build
# only records what to write.
PENDING_STAMP=""
PENDING_SIG=""
commit_bp_stamp() {
    [ -n "$PENDING_STAMP" ] || return 0
    write_bp_stamp "$PENDING_STAMP" "$PENDING_SIG" ||
        sefail "cannot write Android.bp patch stamp: $PENDING_STAMP (outputs are published; the stamp still names the previous patch set)"
}

rollback_published() {
    # Restore every just-published name from prev/, or remove it when there was no
    # previous file.  Uses the caller's $published / $COLLECT_STAGE / $COLLECT_DIR
    # (dynamic scope).  Detects a backup with -e OR -L (C794 review 2): a relative
    # symlink kept in prev/ is dangling there, so a bare -e would miss it and the
    # first target would be deleted and falsely reported restored.  Returns
    # non-zero if any restore step itself failed (the backup is then left in place).
    local n rc=0
    for n in "${published[@]}"; do
        if [ -e "$COLLECT_STAGE/prev/$n" ] || [ -L "$COLLECT_STAGE/prev/$n" ]; then
            mv -f "$COLLECT_STAGE/prev/$n" "$COLLECT_DIR/$n" || rc=1
        else
            rm -f "$COLLECT_DIR/$n" || rc=1
        fi
    done
    return "$rc"
}

engine_build() {  # engine_build <group> [--by-name|--intermediates] <mod> [mod...]
    local group="$1"; shift
    # --by-name:       build module-name targets (all variants)
    # --intermediates: build the 64-bit intermediates .so directly (apex-scoped
    #                  groups, see resolve_intermediate above)
    # default:         build install-path targets (avoids the windows
    #                  host-cross .dll variant, whose mingw prebuilt is absent)
    local BY_NAME=0 INTERMED=0
    if [ "$1" = "--by-name" ]; then BY_NAME=1; shift; fi
    if [ "$1" = "--intermediates" ]; then INTERMED=1; shift; fi
    local MODULES=("$@")
    [ ${#MODULES[@]} -gt 0 ] || sefail "engine_build: no modules"

    # ART build variables: the product config (oh_adapter BoardConfig.mk) is
    # the single source of truth; these exports carry the SAME values as a
    # belt-and-braces guard (device/host read-barrier mismatch corrupts
    # the boot image ABI).
    # AOSP 17 tree is fully synced: no ALLOW_MISSING_DEPENDENCIES / Bazel switch
    # (update_build_debug_report.html R-003).  The Soong env must stay
    # identical across build scripts, or Soong re-analyses the tree back and forth.
    # Single definition shared by every Soong caller (R-068).
    # shellcheck disable=SC1091
    source "$SCRIPT_DIR/inner/aosp_soong_env.sh"
    aosp_soong_env

    cd "$AOSP_ROOT" || sefail "AOSP_ROOT not found: $AOSP_ROOT"
    selog "envsetup + lunch $LUNCH_TARGET (log noise suppressed)"
    # shellcheck disable=SC1091
    source build/envsetup.sh >/dev/null 2>&1 || sefail "envsetup.sh failed"
    lunch "$LUNCH_TARGET" >/dev/null 2>&1 || sefail "lunch $LUNCH_TARGET failed"
    type m >/dev/null 2>&1 || sefail "'m' is not a function after envsetup"

    # BOUND_TARGET: module -> the AOSP_ROOT-relative output handed to m.
    # Collection and the RB self-check read exactly these files after m; they
    # never resolve again (a graph regenerated by m, or a filesystem fallback,
    # could name a file m never built -- C793 review 2).
    # Refuse before anything is indexed, built or published when the stamp could
    # not be written at the end (a directory or symlink there).
    stamp_target_ok "$AOSP_ROOT/out/soong/.adapter_bp_sig" ||
        sefail "cannot write Android.bp patch stamp: $AOSP_ROOT/out/soong/.adapter_bp_sig is not a regular file"
    local NINJA_TARGETS=() mod
    BOUND_TARGET=()
    if [ "$INTERMED" = "1" ]; then
        local t
        for mod in "${MODULES[@]}"; do
            t=$(resolve_intermediate "$mod") || exit 1
            [ -n "$t" ] || sefail "no 64-bit intermediates output for '$mod' in the Soong graph (module absent from the graph, or named differently)"
            NINJA_TARGETS+=("$t")
            BOUND_TARGET[$mod]="$t"
        done
    elif [ "$BY_NAME" = "1" ]; then
        NINJA_TARGETS=("${MODULES[@]}")
    else
        local t
        for mod in "${MODULES[@]}"; do
            if is_intermediate_only "$mod"; then
                t=$(resolve_intermediate "$mod") || exit 1
                [ -n "$t" ] || sefail "no 64-bit intermediates output for '$mod' in the Soong graph"
            else
                t="$PRODUCT_OUT_REL/$(map_artifact "$mod")"
            fi
            NINJA_TARGETS+=("$t")
            BOUND_TARGET[$mod]="$t"
        done
    fi

    if [ "$DRY_RUN" = "1" ]; then
        selog "DRY-RUN: would run: m -j$JOBS ${NINJA_TARGETS[*]}"
        return 0
    fi

    # Every mode builds through `m` (soong_ui), which re-analyses the tree when
    # an Android.bp changed and provides the full build environment.
    #
    # AOSP 17 (2026-11-04, R-038): the --intermediates mode used to call
    # prebuilts ninja on out/combined-*.ninja directly, because under AOSP 14
    # kati's install phase aborted on a duplicate-install rule for ART gtests
    # ("overriding commands for target ...art_artd_tests").  Under AOSP 17 the
    # m-mode groups (bionic, core) pass kati cleanly, while the direct ninja
    # call lacked soong_ui's environment rule after rule: first an empty
    # $OUT_DIR (header-abi-dumper "Duplicate root dir"), then the system
    # python3 3.10 instead of the prebuilt 3.13 on PATH (gen_mterp.py uses
    # 3.12 f-string syntax).  Patching variables one by one does not converge,
    # so the direct call and its stale-graph guard (needed only because direct
    # ninja never re-analysed .bp changes) are gone.
    #
    # Record the .bp patch set for diagnosis after the requested checks pass.
    local BP_SIG BP_STAMP
    BP_SIG=$(set -o pipefail
        find "$SCRIPT_DIR/../src/aosp_patches" -name '*.bp.patch' -type f -print0 \
            | sort -z | xargs -0 cat | md5sum | awk '{print $1}'
    ) || sefail "cannot hash Android.bp patch inputs"
    [[ "$BP_SIG" =~ ^[[:xdigit:]]{32}$ ]] || sefail "invalid Android.bp patch digest"
    BP_STAMP="$AOSP_ROOT/out/soong/.adapter_bp_sig"

    if [ "$INTERMED" = "1" ]; then
        selog "m -j$JOBS <${#NINJA_TARGETS[@]} intermediates targets for: ${MODULES[*]}>"
    else
        selog "m -j$JOBS <${#NINJA_TARGETS[@]} install-path targets for: ${MODULES[*]}>"
    fi
    # errexit stays live inside m, as with the plain call before #223:
    # `m ... || sefail` turns errexit off for every command inside m, so an
    # internal failure followed by a successful command returned 0 (C793
    # review 5).  The subshell keeps a failure from exiting without a message.
    local m_rc=0
    set +e
    (set -e; m -j"$JOBS" "${NINJA_TARGETS[@]}")
    m_rc=$?
    set -e
    [ "$m_rc" -eq 0 ] || sefail "m failed (rc $m_rc)"

    local PRODUCT_OUT="$AOSP_ROOT/$PRODUCT_OUT_REL"
    [ -d "$PRODUCT_OUT" ] || sefail "PRODUCT_OUT missing after build: $PRODUCT_OUT"

    # Read-barrier self-check (device/host read barrier off): device libart must contain zero
    # kUseBakerReadBarrier references.
    # R-038 (2026-11-04): the old target, PRODUCT_OUT/system/lib64/libart.so,
    # does not exist (libart lives in the ART apex), so the check was silently
    # skipped; and any shipped libart.so is stripped -- nm sees no symbols, so
    # a count there is always 0 and proves nothing.  Check the unstripped
    # libart.so of the same link (next to the collected intermediates file),
    # and fail when it is missing or has no symbol table.
    local NSYM=""
    case " ${MODULES[*]} " in *" libart "*)
        local LIBART_REL LIBART_UNSTRIPPED counts RB
        LIBART_REL=${BOUND_TARGET[libart]:-}
        [ -n "$LIBART_REL" ] || sefail "RB self-check: no libart intermediates output in the Soong graph"
        LIBART_UNSTRIPPED="$AOSP_ROOT/$(dirname "$LIBART_REL")/unstripped/libart.so"
        [ -f "$LIBART_UNSTRIPPED" ] || sefail "RB self-check: $LIBART_UNSTRIPPED missing"
        counts=$(set -o pipefail
            nm -C "$LIBART_UNSTRIPPED" | awk '/kUseBakerReadBarrier/ {++refs} END {print NR, refs+0}'
        ) || sefail "RB self-check: cannot scan symbols in $LIBART_UNSTRIPPED"
        read -r NSYM RB <<< "$counts"
        [ "$NSYM" -gt 0 ] || sefail "RB self-check: no symbol table in $LIBART_UNSTRIPPED (result would be meaningless)"
        [ "$RB" = "0" ] || sefail "libart.so has $RB kUseBakerReadBarrier refs (RB leaked in)" ;;
    esac

    # The stamp must not announce a patch set whose outputs never landed (C793
    # review 1): it is written by commit_bp_stamp once everything else succeeded.
    if [ "$COLLECT" = "1" ]; then
        collect_artifacts "$group" "${MODULES[@]}"
    fi
    PENDING_STAMP="$BP_STAMP"
    PENDING_SIG="$BP_SIG"
    if [ -n "$NSYM" ]; then
        selog "RB self-check PASS (unstripped libart.so: 0 refs / $NSYM symbols)"
    fi
    if [ "$COLLECT" = "1" ]; then
        if [ "$group" = "httpengine" ]; then
            selog "httpengine NEEDED gate PASS"
        fi
        selog "DONE: ${#MODULES[@]} artifact(s) in $COLLECT_DIR"
    else
        selog "collect skipped (--no-collect)"
    fi
}

collect_artifacts() {
    local group="$1"
    shift
    # Collect exactly the files m was asked to build (BOUND_TARGET): a valid
    # no-op rebuild leaves them in place, a missing one fails -- no fallback
    # search (C793 review 2).  Every file is copied into a staging directory on
    # the same file system, the staged bytes are checked (ELF 64-bit aarch64,
    # no musl-related dynamic entry, the HttpEngine NEEDED gate), and only then
    # is the group renamed into place, the previous files kept aside until all
    # renames succeeded.  Not crash-atomic: a SIGKILL between two renames can
    # still leave a mixed group; the group transaction with journal and reader
    # check is T47's publish_group (#227, not merged) -- TODO switch to it.
    local mod src rel kind dynamic name size f n i
    local sources=() names=() published=()
    local -A KEPT=() seen=()
    for mod in "$@"; do
        rel=${BOUND_TARGET[$mod]:-}
        [ -n "$rel" ] || sefail "no build target recorded for '$mod': collection is bound to the targets m built"
        src="$AOSP_ROOT/$rel"
        [ -f "$src" ] || sefail "requested artifact missing after m for module '$mod': $src"
        name=${src##*/}
        [ -z "${seen[$name]:-}" ] || sefail "two modules collect the same file name: $name"
        seen["$name"]=1
        if [ "$group" = "httpengine" ]; then
            case "$mod:$name" in
                stable_cronet_libcrypto:libcrypto_httpengine.so) ;;
                stable_cronet_components_cronet_android_cronet:libhttpengine.so) ;;
                *) sefail "httpengine: '$mod' resolved to $name, not its runtime file name" ;;
            esac
        fi
        [ ! -d "$COLLECT_DIR/$name" ] ||
            sefail "artifact destination is a directory: $COLLECT_DIR/$name"
        sources+=("$src")
        names+=("$name")
    done
    if [ "$group" = "httpengine" ] &&
       { [ -z "${seen[libcrypto_httpengine.so]:-}" ] || [ -z "${seen[libhttpengine.so]:-}" ]; }; then
        sefail "httpengine: the pair libcrypto_httpengine.so + libhttpengine.so must be built together"
    fi
    mkdir -p "$COLLECT_DIR" || sefail "cannot create $COLLECT_DIR"
    COLLECT_STAGE=$(mktemp -d "$COLLECT_DIR/.aosp_lib_stage.XXXXXX") ||
        sefail "cannot create a staging directory in $COLLECT_DIR"
    trap 'rm -rf "$COLLECT_STAGE"' EXIT
    for i in "${!sources[@]}"; do
        cp -f "${sources[$i]}" "$COLLECT_STAGE/${names[$i]}" ||
            sefail "cannot stage ${sources[$i]}"
    done
    for i in "${!names[@]}"; do
        f="$COLLECT_STAGE/${names[$i]}"
        kind=$(file -b "$f") || sefail "cannot identify artifact: ${sources[$i]}"
        [[ "$kind" == *"ELF 64-bit"*aarch64* ]] || sefail "${sources[$i]} is not ELF 64-bit aarch64: $kind"
        if [[ "${names[$i]}" == *.so && "$kind" != *"shared object"* ]]; then
            sefail "${sources[$i]} is not an ELF shared object: $kind"
        fi
        dynamic=$(readelf -d "$f") || sefail "cannot scan ELF dynamic entries: ${sources[$i]}"
        [[ "$dynamic" != *[mM][uU][sS][lL]* ]] || sefail "${sources[$i]} has musl-related dynamic entry"
    done
    if [ "$group" = "httpengine" ]; then
        verify_httpengine_needed "$COLLECT_STAGE/libcrypto_httpengine.so" "$COLLECT_STAGE/libhttpengine.so"
    fi
    if [ "$group" = "rs" ]; then
        [ "${#names[@]}" = "${#GROUP_RS[@]}" ] || sefail "rs: collect the complete module group"
        for mod in "${GROUP_RS[@]}"; do
            [ -n "${seen[$mod.so]:-}" ] || sefail "rs: missing staged $mod.so"
        done
        [ ! -d "$COLLECT_DIR/SHA256SUMS" ] || sefail "rs: SHA256SUMS destination is a directory"
        (cd "$COLLECT_STAGE" && sha256sum "${names[@]}" >SHA256SUMS) || sefail "cannot seal RS artifacts"
        python3 -I "$SCRIPT_DIR/../deploy/verify_rs_bundle.py" --artifact-dir "$COLLECT_STAGE" ||
            sefail "RenderScript staged artifacts did not verify"
    fi
    if [ "$group" = rs ]; then
        # Serialize only the publication into this output group. Independent
        # AOSP worktrees may share an adapter collection destination.
        exec 7>"$COLLECT_DIR/.rs-publish.lock" || sefail "cannot open the RS publication lock"
        flock -n 7 || sefail "another collector is publishing the RS library set"
    fi
    mkdir "$COLLECT_STAGE/prev" || sefail "cannot create $COLLECT_STAGE/prev"
    local previous_names=("${names[@]}")
    if [ "$group" = rs ]; then previous_names+=(SHA256SUMS); fi
    for name in "${previous_names[@]}"; do
        if [ -e "$COLLECT_DIR/$name" ] || [ -L "$COLLECT_DIR/$name" ]; then
            # cp -P (not ln): copy by lstat so a symlink is kept AS a symlink rather
            # than hard-linked or dereferenced, deterministically across platforms
            # (C794 review 2).  rollback_published detects it with -e OR -L and
            # moves it back, where a relative link resolves again.
            cp -Pf "$COLLECT_DIR/$name" "$COLLECT_STAGE/prev/$name" ||
                sefail "cannot keep the previous $COLLECT_DIR/$name"
        fi
    done
    if [ "$group" = rs ]; then
        trap 'if ! rollback_published; then trap - EXIT; fi; exit 130' INT
        trap 'if ! rollback_published; then trap - EXIT; fi; exit 143' TERM
        trap 'if ! rollback_published; then trap - EXIT; fi; exit 129' HUP
    fi
    local collected_rs=() message
    # Publish metadata last. Readers verify the seal before consuming a generation.
    if [ "$group" = rs ]; then names+=(SHA256SUMS); fi
    for i in "${!names[@]}"; do
        name=${names[$i]}
        size=$(stat -c%s "$COLLECT_STAGE/$name") || size="?"
        if [ "$group" = rs ]; then published+=("$name"); fi
        if ! mv -f "$COLLECT_STAGE/$name" "$COLLECT_DIR/$name"; then
            if ! rollback_published; then
                trap - EXIT   # keep prev/ for recovery; do not delete the backup
                sefail "cannot publish $name, and restoring a previous file FAILED: $COLLECT_DIR may be a mixed group; the backup is kept in $COLLECT_STAGE/prev"
            fi
            sefail "cannot publish $name; the previous files are back in $COLLECT_DIR"
        fi
        if [ "$group" != rs ]; then published+=("$name"); fi
        KEPT["$name"]=1
        if [ "$group" = rs ]; then
            collected_rs+=("collected $name ($size bytes) <- ${sources[$i]}")
        else
            selog "collected $name ($size bytes) <- ${sources[$i]}"
        fi
    done
    if [ "$group" = rs ]; then
        trap - INT TERM HUP
        exec 7>&-
    fi
    rm -rf "$COLLECT_STAGE"
    trap - EXIT
    # A failed log write must not interrupt an RS generation between renames.
    for message in "${collected_rs[@]}"; do selog "$message"; done

    # Orphan prune (R-041): a module dropped from the list used to leave its
    # old file in the group directory, and deploy shipped it (AOSP 14 32-bit
    # leftovers were found in spawn/ and ndk/).  Only for whole-group runs of
    # groups whose directory this script alone writes (PRUNE_ORPHANS, set in
    # run_group): art/, bionic/, debuggerd/ and graphics/ also hold files other
    # build scripts produce and deploy picks up by path (dex2oat32, linker,
    # crash_dump32, libwebviewchromium_plat_support.so), so they are never
    # pruned.  Orphans are moved, not deleted.
    if [ "${PRUNE_ORPHANS:-0}" = "1" ]; then
        local f moved=0
        local dest="$HOME/out_bak/aosp_lib_orphans_$(date +%Y%m%d)/$(basename "$COLLECT_DIR")"
        for f in "$COLLECT_DIR"/*; do
            [ -f "$f" ] || continue
            [ -n "${KEPT[$(basename "$f")]:-}" ] && continue
            mkdir -p "$dest" || sefail "orphan prune: cannot create $dest"
            mv -f "$f" "$dest/" || sefail "orphan prune: cannot move $f"
            selog "orphan moved: $(basename "$f") -> $dest/"
            moved=$((moved+1))
        done
        selog "orphan prune: $moved file(s) moved"
    fi
}

run_group() {  # run_group <group> [explicit modules...]
    local g="$1"; shift
    if [ "$LIST_MODULES" = 1 ]; then
        if [ $# -gt 0 ]; then printf '%s\n' "$*"; else group_modules "$g"; fi
        return
    fi
    local wrapper="${GROUP_WRAPPER[$g]}"
    [ -n "$wrapper" ] || sefail "unknown group: $g"
    COLLECT_DIR="$COLLECT_ROOT/$g"
    # Orphan prune only for whole-group runs of spawn / ndk (see engine_build).
    PRUNE_ORPHANS=0
    case "$g" in spawn|ndk) [ $# -eq 0 ] && PRUNE_ORPHANS=1 ;; esac
    bash "$SCRIPT_DIR/$wrapper" --preflight-only || exit 1
    local mode=()
    case "$g" in
        art|base|spawn|ndk|httpengine|rs) mode=(--intermediates) ;;
    esac
    if [ $# -gt 0 ]; then
        engine_build "$g" "${mode[@]}" "$@"
    else
        # shellcheck disable=SC2046
        engine_build "$g" "${mode[@]}" $(group_modules "$g")
    fi
}

# ============================================================================
# Args + dispatch
# ============================================================================
usage() { grep '^#   bash' "$0" | sed 's/^# *//'; }

MODULES=()
GROUP=""
JOBS=$(nproc 2>/dev/null || echo 8)
DRY_RUN=0
LIST_MODULES=0
COLLECT=1
while [ $# -gt 0 ]; do
    case "$1" in
        --group=*)    GROUP="${1#*=}" ;;
        --modules=*)  read -r -a MODULES <<< "${1#*=}" ;;
        --dry-run)    DRY_RUN=1 ;;
        --list-modules) LIST_MODULES=1 ;;
        --no-collect) COLLECT=0 ;;
        -j*)          JOBS="${1#-j}" ;;
        -h|--help)    usage; exit 0 ;;
        *) echo "[aosp_lib] unknown arg: $1" >&2; usage; exit 2 ;;
    esac
    shift
done

# Usage errors stop HERE, before P0 below patches the AOSP tree (T177: a call without --group used to apply
# every P0 batch and only then print the usage).  rc 2 = usage error, distinct from a build failure (1).
# There is no default group on purpose: --group=all is a multi-hour build, too costly to start by omission.
if [ -z "$GROUP" ]; then
    echo "[aosp_lib] need --group=<g> (with optional --modules=; the group" >&2
    echo "[aosp_lib] picks which repo-project preflight runs)." >&2
    usage; exit 2
fi
# Exactly one group name, compared whole (a space-separated membership test let --group='bionic core' through).
_valid_group=0
for _g in all "${GROUPS_ALL[@]}"; do [ "$GROUP" = "$_g" ] && _valid_group=1; done
if [ "$_valid_group" != 1 ]; then
    echo "[aosp_lib] unknown group: '$GROUP' (exactly one of: all ${GROUPS_ALL[*]})" >&2
    usage; exit 2
fi
[ "$LIST_MODULES" = 1 ] || selog "group=$GROUP collect root: $COLLECT_ROOT"

dispatch_groups() {
    if [ "$GROUP" != all ]; then
        run_group "$GROUP" "${MODULES[@]}"
        commit_bp_stamp
        return
    fi
    local group_list g
    group_list=$(all_groups) || sefail "cannot enumerate native groups"
    [ -n "$group_list" ] || sefail "no native groups selected"
    for g in $group_list; do
        [ "$LIST_MODULES" = 1 ] || selog "===== group: $g ====="
        run_group "$g"
    done
    commit_bp_stamp
}

if [ "$LIST_MODULES" = 1 ]; then
    dispatch_groups
    exit 0
fi

# --- P0: Bionic-world AOSP source patches ------------------------------------
# Impersonating liblog (system/logging/liblog) + linker ld.config.txt paths
# (bionic/linker).  Same self-contained principle as build_zygote_x.sh: the
# build carries its own restore, so a repo sync does not require running
# restore_after_sync.sh first.  Two-layer idempotent — already-applied is a
# fast no-op.  config.sh provides log_*/run() for the apply component.
# shellcheck disable=SC1091
source "$SCRIPT_DIR/config.sh"
source "$SCRIPT_DIR/inner/apply_aosp_native_patches.sh"
apply_bionic_runtime_patches || sefail "P0 failed — not building on a half-patched tree"
# 2026-08-05: also re-apply the single-file batch (AndroidRuntime.cpp, Android.bp
# set, sqlite, ashmem, libnativehelper.map ...).  Without this, editing one of
# those patches and rebuilding a group silently compiles the STALE tree state —
# the build succeeds and ships an artifact that does not contain the change
# (hit twice on 2026-08-05 with AndroidRuntime.cpp.patch).  .bak model, <2 s
# when everything is already applied.
apply_aosp_singlefile_patches || sefail "P0 failed — single-file patch batch did not apply cleanly"
# 2026-11-02: the libandroidfw batch (AssetManager2.{h,cpp}, Asset.cpp) and its
# apply function were retired with the AOSP 17 migration (direction-1 OH-toolchain
# workarounds; update_build_debug_report.html R-011), so there is no third batch
# to replay here any more.
# 2026-09-14: the ART batch (src/aosp_patches/art/**, git-apply model on ~/aosp/art)
# was the last one only restore_after_sync.sh replayed.  Same failure mode as
# above: after reverse-applying 7 changed ART patches, --group=art compiled the
# stale (pristine) files and shipped a libart.so with 0 of the 180 probe
# checkpoints (bionic_app_fwk_build_debug_report PI-65).  Already-applied is 13 git apply --check, seconds.
# NOTE the git model has no .bak: a CHANGED art patch must first be reverted
# with its OLD copy (git apply -R) before this can apply the new one.
apply_aosp_art_patches || sefail "P0 failed — art patch batch did not apply cleanly"
# 2026-08-06 zygote-x child specialization: oh_os_Zygote.{h,cpp} + the liboh_kit_appsec link-time copy land
# in core/jni, and com_android_internal_os_Zygote.cpp (applied just above)
# includes that header — so the runtime group cannot build without this step.
# Same self-contained principle as the batches above: a repo sync followed by a
# plain build_aosp_lib.sh run must still produce the same artifact.
source "$SCRIPT_DIR/inner/apply_zygote_x_patches.sh"
# bionic, base, and core are prerequisites for building oh-kit (liboh_kit_appsec.so
# links Bionic libc/CRTs, base libselinux, and core liblog); none of them depend on
# zygote-x's libandroid_runtime child specialization, so skip zygote-x patches here
# to break the clean-room bootstrap cycle.
case "$GROUP" in
    bionic|base|core)
        selog "$GROUP: skip zygote-x patches (prerequisite for oh-kit/appsec; no $GROUP member needs them)"
        ;;
    *)
        apply_zygote_x_patches || sefail "P0 failed — zygote-x sources or patches did not land"
        ;;
esac

dispatch_groups
