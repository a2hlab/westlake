#!/bin/bash
# ============================================================================
# apply_aosp_native_patches.sh — AOSP 原生 patch 应用函数库
# ============================================================================
# sourceable 函数库,由 restore_after_sync.sh 与 build_aosp_lib.sh `source` 后调用。
# 应用 src/aosp_patches/art/**/*.patch(ART 修补;AOSP 17 下的现存清单与归类依据见
# doc/report/update_build_debug_report.html R-004)。
#
# 依赖调用方作用域:ADAPTER_ROOT, AOSP_ROOT, DRY_RUN, run(), log_info/log_ok/log_warn
#
# 两层幂等(与 apply_hwui_patches 一致,但用 git apply):Layer1 sig-marker 快速短路 +
# Layer2 逐 patch reverse-check-first。
#
# 本文件三个批次:art 补丁 / 单文件 jni-compat / Bionic runtime。(libandroidfw 批次已于 2026-11-02 退役,见 R-011。)
# build_patches 与 product/bp-disable/cts 属 setup_aosp_build_tree.sh,不在本文件。
# ============================================================================

apply_aosp_art_patches() {
    # RETIRED 2026-07-31: art run-test .bp 批量禁用步骤 — removed, not replaced.
    #
    # It used to neutralise ~720 art run-test/benchmark Android.bp files (writing
    # "// Disabled" into each) and delete three aggregation .bp, via
    # build/inner/apply_aosp_art_bp_edits.py.  That script is deleted with this
    # change.
    #
    # The step was never necessary: Soong builds the targets it is asked for, and
    # this project only ever asks for specific ones (dex2oat-host, libart-host,
    # the cross-compiled ART libs).  The art run-tests are not in any of those
    # dependency graphs, so disabling them bought nothing while permanently
    # rewriting 750 files in the AOSP tree — a large, opaque diff that made every
    # later "is my tree pristine?" question harder to answer.
    #
    # The companion apex_available_platform.patch (28 files) was RETIRED on
    # 2026-08-04 (aosp_lib_adapter_design_v3.html: harmful once ART builds as
    # apex variants); only its 2 Java-side lines survive as
    # art/libartservice_service_java_fixes.patch.  A stale ECS copy of the
    # retired file sat in this directory until 2026-09-14 (scp -r never deletes)
    # and failed on every replay -- the *.patch loop below applies whatever is in
    # src/aosp_patches/art/, so the directory must mirror the local authoritative one.

    log_info "Apply src/aosp_patches/art/**/*.patch (native cross-compile fixes)"
    local ART_PATCH_ROOT="$ADAPTER_ROOT/src/aosp_patches/art"
    if [ ! -d "$ART_PATCH_ROOT" ]; then
        log_warn "art patches skipped — $ART_PATCH_ROOT not present"
        return 0
    fi
    local ART_REPO="$AOSP_ROOT/art"

    # ---- Layer 1: 组件级快速短路 ----
    local marker_dir="$AOSP_ROOT/.adapter_applied"
    local marker="$marker_dir/aosp_native" sig p
    sig=$(find "$ART_PATCH_ROOT" -name '*.patch' -type f | sort | xargs cat 2>/dev/null | md5sum | awk '{print $1}')
    if [ -f "$marker" ] && [ "$(cat "$marker" 2>/dev/null)" = "$sig" ]; then
        local spot
        spot=$(find "$ART_PATCH_ROOT" -name '*.patch' -type f | sort | head -1)
        if [ -n "$spot" ] && (cd "$ART_REPO" && git apply --check --reverse "$spot") 2>/dev/null; then
            log_ok "art patches already applied (sig $sig + spot-check) — skip"
            return 0
        fi
        log_warn "art patches: marker sig matched but spot-check failed — re-checking per-patch"
    fi

    # ---- Layer 2: 逐 patch(reverse-check 在前;art 用 git apply) ----
    local ART_APPLIED=0 ART_SKIPPED=0 ART_FAILED=0
    while IFS= read -r p; do
        [ -z "$p" ] && continue
        if (cd "$ART_REPO" && git apply --check --reverse "$p") 2>/dev/null; then
            ART_SKIPPED=$((ART_SKIPPED+1))                       # already applied
        elif (cd "$ART_REPO" && git apply --check "$p") 2>/dev/null; then
            run "(cd \"$ART_REPO\" && git apply \"$p\")"
            log_ok "art-patch APPLY: $(basename "$p")"
            ART_APPLIED=$((ART_APPLIED+1))
        else
            log_warn "art-patch FAIL: $(basename "$p") (source drift — check manually)"
            ART_FAILED=$((ART_FAILED+1))
        fi
    done < <(find "$ART_PATCH_ROOT" -name "*.patch" -type f | sort)
    log_ok "art patches done: $ART_APPLIED applied / $ART_SKIPPED skipped / $ART_FAILED failed"

    if [ "$ART_FAILED" = "0" ]; then
        run "mkdir -p '$marker_dir' && echo '$sig' > '$marker'"
    fi
    # 2026-09-14: a failed patch is a real failure for the build path
    # (build_aosp_lib.sh Phase 0 aborts on it); restore_after_sync.sh keeps its
    # "|| log_warn" tolerance.  Building on with a patch that did not apply
    # compiles the stale tree and ships an artifact without the change.
    [ "$ART_FAILED" = "0" ]
    [ "$ART_FAILED" = "0" ]
}

# ============================================================================
# libandroidfw modern-API patches -- RETIRED 2026-11-02 (update_build_debug_report.html
# R-011).  The batch (AssetManager2.{h,cpp}, Asset.cpp) existed for the direction-1
# OH-toolchain cross-compile: OH libc++ wanted a complete Theme::Entry for
# std::vector<Entry>, and IncFsFileMap had no operator bool.  AOSP 17 is built by
# Soong with its own libc++, and upstream Asset.cpp now asserts dataMap.data().
# apply_aosp_libandroidfw_patches() and its two call sites were removed with it.
# ============================================================================

# ============================================================================
# icu / AndroidRuntime / Process 等单文件 patches
# 同 .bak 模型;apply 三级 fallback(git apply → patch -p1 → patch -p0)。
# ============================================================================
apply_aosp_singlefile_patches() {
    log_info "Apply aosp_patches single-file patches (icu / AndroidRuntime / Process)"
    # 2026-05-27: 删除悬空条目 external/icu/android_icu4j/Android.bp.patch —— 该 .patch
    # 文件在 src/aosp_patches/ 下从不存在(经核实 src/aosp_patches/external/ 整个目录无任何 patch),
    # 留在清单只会每次 build 报 spurious "patch absent" WARN。如未来确需 patch icu
    # Android.bp,以实际 .patch 文件重新加入。
    # ---- COPY: adapter-authored sources compiled INTO an AOSP module ----------
    # "<src under adapter>|<dst under AOSP>".  These are files we wrote, so they
    # live under src/framework/; src/aosp_patches/ holds only changes to files that exist
    # upstream.  Same compare-before-write shape as BR_COPIES, so a no-op run does
    # not bump mtime and force a needless rebuild.
    local A2C_COPIES=(
        # The four ADisplay_* entry points.  DeviceInfo::updateDisplayInfo()
        # (libs/hwui/DeviceInfo.cpp:41-51) aborts when
        # ADisplay_acquirePhysicalDisplays returns <= 0, and AOSP's implementation
        # can only answer from SurfaceFlinger, which this process does not have.
        # Compiled into libhwui (Android.bp.patch below) so these definitions win
        # over libnativedisplay's for libhwui's own references — the placement
        # direction 1 used against the same abort (hwui_oh_abi_patch.cpp:489+).
        "src/framework/app-bridge/hwui-adisplay/oh_hwui_adisplay.cpp|frameworks/base/libs/hwui/oh_hwui_adisplay.cpp"
        # [C2 NDK AChoreographer] OH vsync source for libgui's DisplayEventReceiver.
        # AChoreographer_getInstance -> Choreographer::getForThread ->
        # DisplayEventReceiver asks SurfaceFlinger, finds none, and initCheck()
        # aborts "dead surfaceflinger" (Flutter 1.ui, Swappy, UE4: 16 apps, native-crash
        # CLUSTERS.md C2).  With the bridge loaded the receiver's BitTube is fed
        # from the OH hardware vsync through the bridge's OhAdapter_Vsync* ABI
        # (surface/jni/oh_ndk_vsync_source.cpp); Choreographer itself stays upstream.
        # Pairs with the gui/DisplayEventReceiver.cpp + gui/Android.bp patches below.
        "src/framework/app-bridge/gui-vsync/oh_display_event_source.cpp|frameworks/native/libs/gui/oh_display_event_source.cpp"
        "src/framework/app-bridge/gui-vsync/oh_display_event_source.h|frameworks/native/libs/gui/oh_display_event_source.h"
        # [DFX] Output bridge to OH faultloggerd.  crash_dump64 unwinds every
        # thread but has nowhere to write the text: this device has no
        # tombstoned, so upstream hands it /dev/null and only the target
        # thread's copy survives (libdebuggerd mirrors that one into the log).
        # OH's faultloggerd hands out exactly such an fd, so we port its
        # protocol rather than port tombstoned + an init service + 3 sockets.
        # Compiled into libtombstoned_client_static by the Android.bp patch
        # below, which is what crash_dump64 links.
        "src/framework/app-bridge/debuggerd-faultlog/oh_faultlog_sink.cpp|system/core/debuggerd/tombstoned/oh_faultlog_sink.cpp"
        # [video decode 2026-09-20] video_decode_adapter_design_v3.html ch4-ch8.
        # (a) OhCodec: the OpenHarmony-backed CodecBase (OH_VideoDecoder over
        #     IPC to av_codec, SA 3011), compiled into libstagefright next to
        #     ACodec; MediaCodec::GetCodecBase (MediaCodec.cpp patch) returns it
        #     for owner "oh.av_codec", so the Java android.media.MediaCodec and
        #     the NDK AMediaCodec faces share it.  (The former whole-face
        #     replacement of NdkMediaCodec.cpp, oh_mediandk_codec.cpp, retired
        #     2026-09-20 -- libmediandk is back on AOSP's NdkMediaCodec.cpp +
        #     the small NdkMediaCodec.cpp.patch below.)
        "src/framework/app-bridge/media/jni/oh_codec.h|frameworks/av/media/libstagefright/oh_codec.h"
        "src/framework/app-bridge/media/jni/oh_codec.cpp|frameworks/av/media/libstagefright/oh_codec.cpp"
        "src/framework/app-bridge/media/jni/oh_audio_codec.h|frameworks/av/media/libstagefright/oh_audio_codec.h"
        "src/framework/app-bridge/media/jni/oh_audio_codec.cpp|frameworks/av/media/libstagefright/oh_audio_codec.cpp"
        "src/framework/app-bridge/media/jni/oh_audio_decoder.h|frameworks/av/media/libstagefright/oh_audio_decoder.h"
        "src/framework/app-bridge/media/jni/oh_audio_decoder.cpp|frameworks/av/media/libstagefright/oh_audio_decoder.cpp"
        # (b) MediaCodecList builder over the OH capability API, so that Java
        #     MediaCodecList lists the decoders (a) can create; compiled into
        #     libstagefright, selected by the MediaCodecList.cpp patch below.
        "src/framework/app-bridge/media/jni/oh_mediacodec_list_builder.cpp|frameworks/av/media/libstagefright/oh_mediacodec_list_builder.cpp"
        # (c) The real OH NDK C headers both TUs compile against (prototypes
        #     for the dlsym bindings, buffer/format/callback types), verbatim
        #     from the oh-kit pristine trees into libstagefright/oh_include/.
        "src/framework/oh-kit/avcodec/pristine/foundation/multimedia/av_codec/interfaces/kits/c/native_avcodec_base.h|frameworks/av/media/libstagefright/oh_include/native_avcodec_base.h"
        "src/framework/oh-kit/avcodec/pristine/foundation/multimedia/av_codec/interfaces/kits/c/native_avcodec_videodecoder.h|frameworks/av/media/libstagefright/oh_include/native_avcodec_videodecoder.h"
        "src/framework/oh-kit/avcodec/pristine/foundation/multimedia/av_codec/interfaces/kits/c/native_avcapability.h|frameworks/av/media/libstagefright/oh_include/native_avcapability.h"
        "src/framework/oh-kit/media_foundation/pristine/foundation/multimedia/media_foundation/interface/kits/c/native_avbuffer.h|frameworks/av/media/libstagefright/oh_include/native_avbuffer.h"
        "src/framework/oh-kit/media_foundation/pristine/foundation/multimedia/media_foundation/interface/kits/c/native_avbuffer_info.h|frameworks/av/media/libstagefright/oh_include/native_avbuffer_info.h"
        "src/framework/oh-kit/media_foundation/pristine/foundation/multimedia/media_foundation/interface/kits/c/native_averrors.h|frameworks/av/media/libstagefright/oh_include/native_averrors.h"
        "src/framework/oh-kit/media_foundation/pristine/foundation/multimedia/media_foundation/interface/kits/c/native_avformat.h|frameworks/av/media/libstagefright/oh_include/native_avformat.h"
        "src/framework/oh-kit/media_foundation/pristine/foundation/multimedia/media_foundation/interface/kits/c/native_avmemory.h|frameworks/av/media/libstagefright/oh_include/native_avmemory.h"
        "src/framework/oh-kit/surface/pristine/foundation/graphic/graphic_surface/interfaces/inner_api/surface/buffer_common.h|frameworks/av/media/libstagefright/oh_include/buffer_common.h"
    )
    local a2c_src a2c_dst
    for rel in "${A2C_COPIES[@]}"; do
        a2c_src="$ADAPTER_ROOT/${rel%%|*}"
        a2c_dst="$AOSP_ROOT/${rel##*|}"
        if [ ! -f "$a2c_src" ]; then
            log_error "A2C: source missing — $a2c_src"
            return 1
        fi
        if [ ! -d "$(dirname "$a2c_dst")" ]; then
            # New sub-directories (e.g. <module>/oh_include/) are ours to make;
            # the module directory itself must exist (AOSP tree incomplete).
            if [ ! -d "$(dirname "$(dirname "$a2c_dst")")" ]; then
                log_error "A2C: target dir missing — $(dirname "$a2c_dst")"
                return 1
            fi
            run "mkdir -p '$(dirname "$a2c_dst")'"
        fi
        if [ -f "$a2c_dst" ] && cmp -s "$a2c_src" "$a2c_dst"; then
            continue
        fi
        run "cp '$a2c_src' '$a2c_dst'"
        log_ok "A2C COPY: $rel"
    done

    local A2C_PATCHES=(
        "frameworks/native/libs/binder/include/binder/Parcel.h.patch"
        # [video decode 2026-09-20] pair with the media/ A2C_COPIES entries
        # (video_decode_adapter_design_v3.html ch4/ch6/ch8):
        #  - libstagefright srcs += oh_codec.cpp + oh_mediacodec_list_builder.cpp
        #    (+ oh_include);
        #  - MediaCodec.cpp/.h + CodecBase.h: GetCodecBase -> OhCodec for owner
        #    "oh.av_codec"; adapter-owned output window as the
        #    "oh-native-window" pointer entry / setOhWindow (mSurface stays
        #    empty, no libgui-Surface path is entered);
        #  - MediaCodecList::GetBuilders() -> the OH builder alone when the
        #    adapter bridge is loaded;
        #  - NdkMediaCodec.cpp (AOSP original, libmediandk): the two
        #    (Surface*)window casts route adapter windows the same way;
        #  - android_media_MediaCodec.cpp/.h (libmedia_jni): Java Surface ->
        #    adapter window detection at configure / setOutputSurface.
        # Rebuild: --group=spawn --modules="libstagefright libmediandk",
        #          --group=ndk --modules=libmedia_jni.
        "frameworks/av/media/libstagefright/Android.bp.patch"
        "frameworks/av/media/libstagefright/MediaCodecList.cpp.patch"
        "frameworks/av/media/libstagefright/MediaCodec.cpp.patch"
        "frameworks/av/media/libstagefright/include/media/stagefright/MediaCodec.h.patch"
        "frameworks/av/media/libstagefright/include/media/stagefright/CodecBase.h.patch"
        "frameworks/av/media/ndk/NdkMediaCodec.cpp.patch"
        "frameworks/base/media/jni/android_media_MediaCodec.cpp.patch"
        "frameworks/base/media/jni/android_media_MediaCodec.h.patch"
        # Pairs with the A2C_COPIES entry above: adds oh_hwui_adisplay.cpp to
        # libhwui's srcs.  Kept next to the copy it depends on rather than with
        # the other hwui patches further down, so the two cannot drift apart.
        "frameworks/base/libs/hwui/Android.bp.patch"
        # AndroidRuntime.cpp.patch retired 2026-08-18 (bionic_app_fwk_build_debug_report
        # PI-7(b) closed): it held the [REGPROBE] per-registration diagnostic
        # installed for the IAbilityManager vtable case (resolved 2026-08-06)
        # after the original corrupt patch was retired (same report, PI-5).  158 log lines per zygote start; source
        # back to pristine (.bak == git HEAD, verified before removal).
        # [diag] fd_utils.cpp: spell out errno + the live readlink target when the
        # zygote fork aborts on a descriptor, because the bare "Unable to stat N"
        # cannot distinguish a permission problem from the fd-reuse race that
        # actually happens here (2026-08-06).
        "frameworks/base/core/jni/fd_utils.cpp.patch"
        # [zygote-x] OhGetControlSocket fallback: android_get_control_socket()
        # demands the fd be bound at /dev/socket/<name>; on OH the zygote
        # sockets live at /dev/unix/socket/{Zygote,UsapPoolPrimary} (bridged
        # into ANDROID_SOCKET_* env by oh_zygote_bootstrap).  Without the
        # fallback gUsapPoolSocketFD stays -1 and the fork child dies in
        # DetachDescriptors: dup3(devnull, -1) -> EBADF (2026-08-06).
        "frameworks/base/core/jni/com_android_internal_os_Zygote.cpp.patch"
        # [2026-08-06] ApkAssets NativeLoad: remap the hard-coded
        # AssetManager.FRAMEWORK_APK_PATH (/system/framework/framework-res.apk)
        # to the OH-side Android asset root /system/android/framework/.  On this
        # device /system/framework belongs to OH (ArkTS .abc); without the remap
        # the first getSystemContext() throws IOException and the app
        # self-SIGKILLs via KillApplicationHandler.
        "frameworks/base/core/jni/android_content_res_ApkAssets.cpp.patch"
        # android_util_Process.cpp.patch RETIRED 2026-11-02 (R-010): it only
        # declared androidSet/GetThreadPriority for the direction-1 musl
        # cross-compile, which lacked __ANDROID__; Soong builds define it.
        # 2026-06-24 GAP-D input migration: real AOSP input.cpp/looper.cpp binder-decoupling.
        # looper.cpp: drop IPCThreadState::flushCommands (no binder in native loop).
        # input.cpp: AInputQueue_* -> P1 idle (drop android::InputQueue/InputTransport dep;
        #            P2 wires OH MMI producer). See doc/retired/design/compat/aosp_ndk_adapter_design.html.
        "frameworks/base/native/android/looper.cpp.patch"
        # 2026-06-30 GAP-D P2: input.cpp.patch (AInputQueue idle stub) REMOVED;
        # AInputQueue_* restored to real AOSP (delegate android::InputQueue).
        # 2026-07-02 SQLite: disable unixFullPathname ancestor symlink-walk
        # (comments out #define HAVE_READLINK/HAVE_LSTAT). lstat(/data/app) hits
        # normal_hap SELinux getattr gap on data_app_file -> SQLITE_CANTOPEN.
        # Fixes gallery Room DB creation. See doc/retired/design/sub-service/SQLite_JNI_Adapter_design_v2.html.
        # AOSP 17: the patch targets sqlite-autoconf-3500600/sqlite3.c, the copy
        # selected by RELEASE_PACKAGE_LIBSQLITE3 for this product (R-007 in
        # doc/report/update_build_debug_report.html).  Re-target it if that flag
        # changes.
        # 2026-07-23 孤儿审计补录：以下两处早已改在 ECS 源码树上但从无 patch，
        # repo sync 后必丢（tool/edit.md §6 的审计方法查出）。
        #   MotionEvent: 补 #include <sstream> 的补丁已于 2026-11-02 退役（R-010）
        #                ——缺传递包含是方向一 musl 交叉编译的问题，Soong 原生编译无此问题。
        #   NativeAllocationRegistry: 2026-05-01 的 null-guard 已于 2026-11-02
        #                退役（R-007）——返回 0 的 nGetNativeFinalizer 实现只存在于
        #                已退役的 src/framework/retired/android-runtime，方向二无此来源；
        #                保留该守卫只会掩盖今后新出现的同类缺陷。
        # 2026-08-07 Surface 域：本进程无 SurfaceFlinger，Surface/SurfaceControl
        # 句柄都是适配层对象，原生实现 reinterpret_cast 后解引用即 SIGSEGV/SIGBUS
        # 且崩在 libgui 内无我方日志。patch 经 dlsym 取 liboh_adapter_bridge.so 的
        # 钩子（不能用 weak：bridge 在 libandroid_runtime 重定位后才 dlopen），
        # 句柄非我方时原样落回 AOSP 实现。
        "frameworks/base/core/jni/android_view_Surface.cpp.patch"
        # hwui RenderThread (AOSP 17 version, R-011): DummyVsyncSource with a real
        # frame deadline, used unconditionally (AChoreographer_create blocks forever
        # without SurfaceFlinger).  The AOSP 14 ASurfaceControlFunctions hunk is gone
        # with the class itself; hwui 17 takes sp<SurfaceControl> directly.
        "frameworks/base/libs/hwui/renderthread/RenderThread.cpp.patch"
        # DeviceInfo.cpp.patch ([diag] maxTextureSize caller probe) RETIRED 2026-11-02 (R-011).
        # 2026-08-08 ReliableSurface::init 中性化。ANativeWindow interceptor 是
        # AOSP 私有扩展（system/window.h:251-257 逐条标 /* private */），OH 无
        # 对等物；交给 hwui 的窗口是 AdapterAnw（oh_anw_wrap 包 OHNativeWindow），
        # 其 perform 对 op 41-47 返 -ENOENT，而上游每个注册点都是
        # LOG_ALWAYS_FATAL_IF —— 设备实证为 "Failed to set cancelBuffer
        # interceptor: error = -2" 后 RenderThread SIGABRT。不装 hook 即恢复
        # 方向一那个在本设备出过画面的 pass-through 形态；reserveNext 无需改，
        # 上游 DISABLE_BUFFER_PREFETCH 本就是 true（ReliableSurface.cpp:31）。
        "frameworks/base/libs/hwui/renderthread/ReliableSurface.cpp.patch"
        # 2026-11-11 BLASTBufferQueue B-1（graphics_rendering_design_v3 5.7.3）：
        # AOSP 17 的 HardwareRenderer JNI 对 ViewRootImpl 交来的 SurfaceControl /
        # BLASTBufferQueue 句柄做 sp::fromExisting，并把 Transaction 句柄当
        # SurfaceComposerClient::Transaction。本进程这三类对象都是适配层对象
        # （liboh_adapter_bridge.so 的 OhSurfaceControl / OhBlastQueue / OhTransaction）。
        # patch 经 dlsym 取 bridge 钩子判别：适配层 SC / BBQ 交给 hwui 的是 nullptr
        # （SkiaPipeline 空 BBQ 安全，数据面走 setSurface 的 AdapterAnw），适配层
        # Transaction 的 merge / gather 交 OhBlastQueue；非适配层句柄原样走 AOSP。
        # libhwui 属 graphics 组：build_aosp_lib.sh --group=graphics --modules=libhwui。
        "frameworks/base/libs/hwui/jni/android_graphics_HardwareRenderer.cpp.patch"
        # 2026-08-07 SurfaceControl 安全网：AOSP 108 个 native 里 92 个未被我方
        # 重注册覆盖，它们把 Java 传来的句柄盲 cast 成 android::SurfaceControl /
        # Transaction 后解引用，拿到我方对象即崩（已实证 nativeGetHandle /
        # nativeSetTransformHint / nativeSetExtendedRangeBrightness 三个都在冷启动
        # 路径上，可达性无法事先靠推理划定）。73 处守卫由脚本按签名自动插入：
        # 句柄属我方则按名报错并提前返回，不属我方则一行不改走原生。
        # 这是方向一「106/108 全覆盖」的 No-Stub 合规版——保留覆盖率，去掉静默。
        "frameworks/base/core/jni/android_view_SurfaceControl.cpp.patch"
        # 2026-07-23 孤儿审计补录（第二批）：8 个 Android.bp 带真实功能改动
        # （apex_available:platform / vndk enabled / stub 库裁剪等），此前无 patch。
        # 注意与 build/inner/disabled_bp_files.txt 分工：那份清单负责「整file清空」
        # 的 .bp，这里负责「有内容编辑」的 .bp，两者互斥不重叠。
        "external/apache-xml/Android.bp.patch"
        "external/bouncycastle/Android.bp.patch"
        # [2026-08-06] RETIRED external/lzma/Android.bp.patch: it adds a vndk
        # property to a `cc_library { name: "liblzma" }` block that does not
        # exist in this partial-sync tree (the file there is just `subdirs =
        # ["C"]`), so it has been failing silently for a long time -- exposed
        # the moment apply failures became fatal.  Every recent build produced
        # working artifacts without it, so it is not needed; regenerate against
        # the current tree if a future group ever requires the vndk property.
        "external/okhttp/Android.bp.patch"
        # 2026-11-02 RETIRED frameworks/base/Android.bp.patch, api/Android.bp.patch,
        # api/StubLibraries.bp.patch: AOSP 14 build-tree workarounds (missing
        # updatable stubs, check_api inputs, system_server jars).  On the fully
        # synced AOSP 17 tree Soong analysis passes without them (m
        # framework-minus-apex RC=0); see update_build_debug_report.html R-008.
        "libcore/JavaLibrary.bp.patch"
        "external/sqlite/dist/sqlite-autoconf-3500600/sqlite3.c.patch"
        # 2026-07-30 ashmem: get_ashmem_device_path() returns bare /dev/ashmem
        # instead of /dev/ashmem<boot_id>. boot_id is proc_boot_id:s0 and we run
        # as u:r:appspawn:s0, so the read failed and the function returned "",
        # making ashmem unavailable outright. Matches what OH itself opens
        # (c_utils ashmem.cpp:60). See doc/retired/design/compat/property_and_sharedmemory_adapter_design.html.
        "system/core/libcutils/ashmem-dev.cpp.patch"
        # 2026-08-05 libicu_jni link fix: tag the six LIBNATIVEHELPER_S symbols
        # with "# apex".  libicu_jni (apex_available: com.android.i18n) and
        # libnativehelper (com.android.art{,.debug}) have non-identical
        # apex_available lists, so android.AvailableToSameApexes (soong
        # android/apex.go:506, exact-equality) is false and ShouldUseStubForApex
        # (soong cc/cc.go:3391) redirects the dep to libnativehelper's APEX STUB
        # variant.  That stub is generated with "--apex --no-ndk"
        # (cc/library.go:1285,1291-1293 — libnativehelper is NotInPlatform and its
        # ndk_library block is commented out at libnativehelper/Android.bp:236),
        # and symbolfile Filter.should_omit_symbol (cc/symbolfile/__init__.py:259)
        # drops every symbol that carries no mode tag.  AOSP 14's map.txt tags
        # none, so ndkstubgen/__init__.py:62 emitted a 0-byte stub.map and lld
        # aborted with "stub.map:1: unexpected EOF" (reproduced directly).
        # Only the link-time stub .so is affected: the impl variant does not use
        # this file as a version script, so the deployed libnativehelper.so is
        # byte-identical (md5 c0f7258ad4eca82270340e7f1ce5f2e5 before and after).
        "libnativehelper/libnativehelper.map.txt.patch"
        # 2026-08-06 zygote-x child specialization: export the libselinux context API
        # (context_new/str/free/type_set + security_check_context).  They are
        # already compiled in (Android.bp srcs src/context.c,
        # src/check_context.c) but the version script demoted them to LOCAL
        # (verified FUNC LOCAL in the unstripped .so); the OH hap-domain port
        # in src/framework/oh-kit/appsec needs them.  Exporting beats re-porting
        # upstream context.c, which would duplicate a stateful implementation.
        "external/selinux/libselinux/exported.map.txt.patch"
        # [GPU] EGL Loader: two hunks that make AOSP's driver search work on
        # OH.  (1) all three HAL_SUBNAME_KEY_PROPERTIES are permanently empty
        # here because OH has no Android property area, so the suffix loop never
        # tries anything -- fall back to the constant suffix "mali", i.e.
        # libGLES_mali.so.  (2) point the driver directory at /system/android/lib64/egl (AOSP 17),
        # because we do not put files into OH's /vendor/lib/egl (memory
        # feedback_follow_oh_paths_no_pollution: patch AOSP to know OH's layout
        # rather than move files).  Design:
        # doc/design/compat/aosp_egl_compat_oh_gpu_design_v3.html section 7.1.
        "frameworks/native/opengl/libs/EGL/Loader.cpp.patch"
        # [6.7] EGL wrapper directory.  Loader.cpp hardcodes EGL_WRAPPER_DIR to
        # /system/lib (32-bit), which on this device is OH's own library
        # directory -- the three AOSP wrappers (libEGL / libGLESv1_CM /
        # libGLESv2) are not there and must not be installed there
        # (feedback_follow_oh_paths_no_pollution).  They live in the Bionic
        # world root, so point the constant at it via the #ifndef override the
        # upstream source provides.  Without this, load_wrapper() returns null
        # and Loader.cpp:313 LOG_ALWAYS_FATAL_IF aborts the calling thread with
        # "couldn't load system EGL wrapper libraries" -- measured 2026-08-10
        # as a RenderThread SIGABRT right after the Mali driver loaded fine.
        "frameworks/native/opengl/libs/Android.bp.patch"
        # [media 补库] libmedia's IMediaDeathNotifier::getMediaPlayerService spins
        # forever on getService("media.player").  Bounded (6 tries, 3 s) then
        # null so MediaPlayer::setDataSource fails instead of hanging the
        # caller's thread; the in-process IMediaPlayerService of the
        # system-player bridge (media_playback_adapter_design_v3.html ch4.3) will
        # answer the name later and the hunk stops triggering.  libmedia is in
        # the spawn group: rebuild with --group=spawn --modules=libmedia.
        "frameworks/av/media/libmedia/IMediaDeathNotifier.cpp.patch"
        # [TextureView 2026-09-16] SurfaceTexture over OH_NativeImage
        # (graphics_rendering_design_v3.html 第 7 章 ch5/ch6).  No gralloc in this
        # process: libgui BufferQueue + GLConsumer abort on the first dequeue
        # (GraphicBufferMapper "gralloc-mapper is missing", toutiao video page).
        # core/jni: nativeInit builds the adapter's OhSurfaceTexture (bridge,
        # dlsym hooks like android_view_Surface.cpp); the five consumers of
        # SurfaceTexture_getProducer take the producer ANativeWindow through the
        # new android_SurfaceTexture_getOhWindow instead of new Surface(producer).
        # hwui: DeferredLayerUpdater wraps the OH-bound external texture as an
        # SkImage (no AHardwareBuffer); TextureLayer JNI reads mSurfaceTexture
        # itself because libhwui does not link libandroid_runtime.
        # Rebuild: bridge + --group=runtime (libandroid_runtime) + --group=graphics (libhwui).
        "frameworks/base/core/jni/include/android_runtime/android_graphics_SurfaceTexture.h.patch"
        "frameworks/base/core/jni/android_graphics_SurfaceTexture.cpp.patch"
        "frameworks/base/core/jni/android_view_TextureView.cpp.patch"
        "frameworks/base/core/jni/android_opengl_EGL14.cpp.patch"
        "frameworks/base/core/jni/com_google_android_gles_jni_EGLImpl.cpp.patch"
        "frameworks/base/libs/hwui/DeferredLayerUpdater.h.patch"
        "frameworks/base/libs/hwui/DeferredLayerUpdater.cpp.patch"
        "frameworks/base/libs/hwui/jni/android_graphics_TextureLayer.cpp.patch"
        # [DFX] debuggerd handler: single hunk, and it is a PATH ADAPTATION,
        # not a workaround -- CRASH_DUMP_PATH must name the Bionic world's own
        # bin dir (/system/android/bin/crash_dump64) because there is no /apex
        # tree on OH and we do not fabricate one.  The four deviations that used
        # to live here and in debuggerd_fallback.cpp (inline single-frame
        # _Unwind_Backtrace, the no_crash_dump dispatch switch, the relaxed
        # fallback dispatch, and the stderr output rewrite) were retired on
        # 2026-09-08 once crash_dump64 plus the faultloggerd output bridge made
        # both dump paths produce full all-thread files on their own; see
        # doc/report/bionic_app_fwk_build_debug_report.html PI-53.  Do not re-add them: the current capability does not
        # depend on any of them.
        "system/core/debuggerd/handler/debuggerd_handler.cpp.patch"
        # [DFX] Pairs with the oh_faultlog_sink.cpp COPY above: tombstoned_connect()
        # asks OH faultloggerd for the output fd first and only falls back to the
        # upstream tombstoned path when that fails, and tombstoned_notify_completion()
        # short-circuits for our socket (OH has no second-stage completion protocol).
        "system/core/debuggerd/tombstoned/tombstoned_client.cpp.patch"
        # [DFX] Adds oh_faultlog_sink.cpp to the srcs of both libtombstoned_client
        # (shared) and libtombstoned_client_static: both compile the patched
        # tombstoned_client.cpp, so both need the sink (R-038).
        "system/core/debuggerd/Android.bp.patch"
        # [C2 NDK AChoreographer] pairs with the gui-vsync COPY above.  The
        # constructor attaches the adapter source before any SurfaceFlinger lookup
        # when liboh_adapter_bridge.so is loaded (RTLD_NOLOAD); the destructor
        # detaches; setVsyncRate / requestNextVsync / getLatestVsyncEventData go to
        # the source while it is attached.  No member is added: the receiver is
        # embedded in DisplayEventDispatcher, compiled into other libraries.
        # Android.bp: oh_display_event_source.cpp joins libgui-sources.
        # Rebuild: bridge + --group=spawn --modules=libgui.
        "frameworks/native/libs/gui/DisplayEventReceiver.cpp.patch"
        "frameworks/native/libs/gui/Android.bp.patch"
        "frameworks/base/libs/hwui/Gainmap.cpp.patch"
        "frameworks/base/libs/hwui/Gainmap.h.patch"
        "frameworks/base/libs/hwui/HardwareBitmapUploader.cpp.patch"
        "frameworks/base/libs/hwui/hwui/Bitmap.cpp.patch"
        "frameworks/base/libs/hwui/jni/Bitmap.cpp.patch"
        "frameworks/base/libs/hwui/jni/BitmapFactory.cpp.patch"
        "frameworks/base/libs/hwui/jni/ImageDecoder.cpp.patch"
        # [r5d] BoringSSL 26Q2 WrapWithPoison marks EVP_CIPHER_CTX poisoned on
        # EVP_CipherFinal_ex failure (e.g. BadPaddingException), while Conscrypt
        # OpenSSLEvpCipher skips reset() on exception. Reset ctx back to its
        # saved key/oiv in NativeCrypto_EVP_CipherFinal_ex so reused Cipher
        # instances obey JCA reset semantics (fixes Microsoft Copilot launch #2).
        "external/conscrypt/common/src/jni/main/cpp/conscrypt/native_crypto.cc.patch"
    )
    local patch_rel p target_rel target
    for patch_rel in "${A2C_PATCHES[@]}"; do
        p="$ADAPTER_ROOT/src/aosp_patches/$patch_rel"
        target_rel="${patch_rel%.patch}"
        target="$AOSP_ROOT/$target_rel"
        if [ ! -f "$p" ]; then log_warn "jni-compat skipped (patch absent): $p"; continue; fi
        if [ ! -f "$target" ]; then log_warn "jni-compat skipped (target absent): $target"; continue; fi
        if [ "${DRY_RUN:-0}" = "1" ]; then
            # 同 libandroidfw 段:.bak 模型天然幂等,dry-run 仅预览不改文件(避免误报 FAILED)。
            log_info "jni-compat [dry] $patch_rel: would restore .bak + re-apply (idempotent)"
            continue
        fi
        if [ ! -f "${target}.bak" ]; then run "cp \"$target\" \"${target}.bak\""; fi
        run "cp \"${target}.bak\" \"$target\""
        # 2026-07-27: reverse-check FIRST, mirroring the art-patch loop above and the OH-side patch loops.
        # Without it, an ALREADY-APPLIED patch falls through all three apply
        # attempts (git apply and both patch(1) modes correctly refuse to apply it
        # twice) and lands in the failure branch, printing
        # "apply FAILED — manual inspection needed". That is the normal steady
        # state on any incremental build, so every full build printed a handful of
        # scary-but-meaningless warnings — and real failures were indistinguishable
        # from them. Verified 2026-07-27: all four "failing" patches
        # (external/lzma, frameworks/base, api/Android.bp, api/StubLibraries.bp)
        # were in fact already applied, confirmed by inspecting the target files.
        if (cd "$AOSP_ROOT" && git apply --reverse --check "$p") 2>/dev/null; then
            log_ok "jni-compat already applied (reverse-check passed) — skip: $patch_rel"
        elif (cd "$AOSP_ROOT" && git apply --check "$p") 2>/dev/null; then
            run "(cd \"$AOSP_ROOT\" && git apply \"$p\")"
            log_ok "jni-compat applied (git apply): $patch_rel"
        elif patch -p1 -d "$AOSP_ROOT" < "$p" >/dev/null 2>&1; then
            log_ok "jni-compat applied (patch -p1): $patch_rel"
        elif patch -p0 "$target" < "$p" >/dev/null 2>&1; then
            log_ok "jni-compat applied (patch -p0): $patch_rel"
        else
            # 2026-08-06: was log_warn, which let a CORRUPT patch fail silently
            # for weeks -- AndroidRuntime.cpp.patch ("error: corrupt patch at
            # line 199") never applied, so every build used pristine sources
            # while the patch file claimed otherwise.  A patch that cannot be
            # applied breaks the single-command recovery rule, so it is fatal.
            log_error "jni-compat apply FAILED for $patch_rel — neither appliable nor already applied (corrupt patch? stale context?)"
            exit 1
        fi
    done
}

# ============================================================================
# Bionic-world runtime patches (direction 2, 2026-08-05)
# 冒名 liblog(hilog 后端) + Bionic linker 的 ld.config.txt 配置路径。两件服务整个 Bionic
# 世界(zygote-x/appspawn-x Bionic 化),不属于任何单一 spawner,故归本文件。
# 调用方:restore_after_sync.sh 与 build_aosp_lib.sh Phase 0(构建自带恢复)。
# 两层幂等,COPY+patch 混合,模型与 apply_zygote_x_patches 相同。
# 依赖调用方作用域:ADAPTER_ROOT, AOSP_ROOT, DRY_RUN, run(), log_* — config.sh 提供。
# ============================================================================
apply_bionic_runtime_patches() {
    log_info "Bionic runtime: apply Bionic-world runtime patches (impersonating liblog + linker config path)"

    # "<src under adapter>|<dst under AOSP>": oh_hilog_transport.cpp is code we
    # wrote, so it lives under src/framework/ -- src/aosp_patches/ holds only changes to
    # files that exist upstream.
    local BR_COPIES=(
        "src/framework/app-bridge/liblog-hilog/oh_hilog_transport.cpp|system/logging/liblog/oh_hilog_transport.cpp"
        # [atrace] OpenHarmony parameter gate compiled into libcutils: trace-dev.inc
        # takes its sequence number and tag mask from it, so the hitrace command
        # (debug.hitrace.tags.enableflags) switches the AOSP ATRACE_* marks too.
        # oh_sys_param.h is OH's public param/sys_param.h, verbatim from the
        # oh-kit begetutil pristine (self-contained header; supplies the inline
        # CachedParameterGetChanged).  Design: debug_bridge_design_v3.html.
        "src/framework/app-bridge/atrace-hitrace/oh_atrace_param_gate.cpp|system/core/libcutils/oh_atrace_param_gate.cpp"
        "src/framework/oh-kit/begetutil/pristine/base/startup/init/interfaces/innerkits/include/param/sys_param.h|system/core/libcutils/oh_sys_param.h"
        # [T-7 stage 3] the same header for liblog: oh_hilog_transport.cpp reads
        # the hilog level parameters through it to classify every Android tag
        # into the AOSP / Zygote / Adapter_Java switch items and drop lines
        # below their threshold.  Design: debug_bridge_design_v3.html.
        "src/framework/oh-kit/begetutil/pristine/base/startup/init/interfaces/innerkits/include/param/sys_param.h|system/logging/liblog/oh_sys_param.h"
        # [T-7 Adapter_Probe] OH_PROBE(...) for every liblog client (ART, hwui, ...):
        # gated by oh_adapter_probe_on() exported from liblog (liblog.map.txt.patch).
        "src/framework/app-bridge/liblog-hilog/include/log/oh_probe.h|system/logging/liblog/include/log/oh_probe.h"
    )
    local BR_PATCHES=(
        "system/logging/liblog/Android.bp.patch"
        # [T-7 Adapter_Probe] exports oh_adapter_probe_on (a LIBLOG_OH version
        # block, also in the stubs ART links against).
        "system/logging/liblog/liblog.map.txt.patch"
        # [L2] __android_log_logd_logger bypasses the __android_log_set_logger
        # dispatcher, and it is the function libbase (hence ART's LogdLogger)
        # calls directly — so ART LOG()/CHECK()/LOG(FATAL) never reached hilog.
        # Its body now delegates to oh_hilog_transport.cpp's single write end.
        "system/logging/liblog/logger_write.cpp.patch"
        "bionic/linker/linker.cpp.patch"
        # [property area] path override — restores __system_property_set_filename()
        # (AOSP ships it as a deprecated stub) so the area can live where the OH
        # appspawn domain may write.  The second patch makes SystemProperties::InitContexts()
        # probe that same area instead of the hard-coded /dev/__properties__.
        # Design: doc/design/compat/bionic_customize_impl_design_v3.html.
        "bionic/libc/bionic/system_property_api.cpp.patch"
        "bionic/libc/system_properties/system_properties.cpp.patch"
        # [RC-55] Fix Bionic in-process DNS resolver (ANDROID_DNS_MODE=local)
        # PendingReqInfo UAF: pthread_cond_destroy + free while waiters in
        # pthread_cond_timedwait still decrement cond.waiters at chunk +8.
        "bionic/libc/dns/resolv/res_cache.c.patch"
        # [r5d] Redirect Android ICU directory scans (/system/usr/icu and
        # /apex/com.android.i18n/etc/icu) to /system/android/etc/icu in Bionic
        # opendir() (also used by scandir()) so native libs like ByteDance
        # libtttext_lite.so discover icudt78l.dat matching Android libicuuc.so
        # instead of OH's /system/usr/icu/icudt74l.dat.
        "bionic/libc/bionic/dirent.cpp.patch"
        # contexts_serialized.cpp.patch retired 2026-11-02: AOSP 17 already
        # loads property_info from the area directory in use (R-004).
        # [atrace] pairs with the two libcutils COPY entries above: atrace_init /
        # atrace_get_property read the OH parameter gate instead of the Bionic
        # property serial; Android.bp adds the gate source to libcutils.
        "system/core/libcutils/trace-dev.inc.patch"
        "system/core/libcutils/Android.bp.patch"
    )

    # ---- Layer 1: 组件级快速短路 ----
    local marker_dir="$AOSP_ROOT/.adapter_applied"
    local marker="$marker_dir/bionic_runtime" sig rel
    # BR_COPIES entries are "<src>|<dst>" pairs whose source lives under
    # src/framework/, BR_PATCHES are plain paths under src/aosp_patches/ -- hashing them
    # the same way silently missed every edit to the copied source.
    sig=$( { for rel in "${BR_COPIES[@]}"; do
                 cat "$ADAPTER_ROOT/${rel%%|*}" 2>/dev/null
             done
             for rel in "${BR_PATCHES[@]}"; do
                 cat "$ADAPTER_ROOT/src/aosp_patches/$rel" 2>/dev/null
             done } | md5sum | awk '{print $1}')
    if [ -f "$marker" ] && [ "$(cat "$marker" 2>/dev/null)" = "$sig" ]; then
        local spot="$ADAPTER_ROOT/src/aosp_patches/${BR_PATCHES[0]}"
        if [ -f "$spot" ] && (cd "$AOSP_ROOT" && git apply --check --reverse "$spot") 2>/dev/null; then
            log_ok "Bionic runtime: patches already applied (sig $sig + spot-check) — skip"
            return 0
        fi
        log_warn "Bionic runtime: marker sig matched but spot-check failed — re-checking per item"
    fi

    # ---- COPY: 新增文件(内容不同才写,幂等且不刷新 mtime 触发无谓重编) ----
    local BR_COPIED=0 src dst
    for rel in "${BR_COPIES[@]}"; do
        src="$ADAPTER_ROOT/${rel%%|*}"
        dst="$AOSP_ROOT/${rel##*|}"
        if [ ! -f "$src" ]; then
            log_error "Bionic runtime: source missing — $src"
            return 1
        fi
        if [ ! -d "$(dirname "$dst")" ]; then
            log_error "Bionic runtime: target dir missing — $(dirname "$dst") (AOSP tree incomplete)"
            return 1
        fi
        if [ -f "$dst" ] && cmp -s "$src" "$dst"; then
            continue
        fi
        run "cp '$src' '$dst'"
        log_ok "Bionic runtime COPY: $rel"
        BR_COPIED=$((BR_COPIED+1))
    done

    # ---- Layer 2: 逐 patch(reverse-check 在前;git apply) ----
    local BR_APPLIED=0 BR_SKIPPED=0 BR_FAILED=0 patch_file
    for rel in "${BR_PATCHES[@]}"; do
        patch_file="$ADAPTER_ROOT/src/aosp_patches/$rel"
        if [ ! -f "$patch_file" ]; then
            log_error "Bionic runtime: patch missing — $rel"
            BR_FAILED=$((BR_FAILED+1))
            continue
        fi
        if (cd "$AOSP_ROOT" && git apply --check --reverse "$patch_file") 2>/dev/null; then
            BR_SKIPPED=$((BR_SKIPPED+1))                       # already applied
        elif (cd "$AOSP_ROOT" && git apply --check "$patch_file") 2>/dev/null; then
            run "(cd \"$AOSP_ROOT\" && git apply \"$patch_file\")"
            log_ok "Bionic runtime APPLY: $(basename "$rel")"
            BR_APPLIED=$((BR_APPLIED+1))
        else
            log_warn "Bionic runtime FAIL: $(basename "$rel") (neither forward nor reverse — source drift)"
            BR_FAILED=$((BR_FAILED+1))
        fi
    done

    log_ok "Bionic runtime done: $BR_COPIED copied / $BR_APPLIED applied / $BR_SKIPPED skipped / $BR_FAILED failed"

    if [ "$BR_FAILED" = "0" ]; then
        run "mkdir -p '$marker_dir' && echo '$sig' > '$marker'"
    fi
    [ "$BR_FAILED" = "0" ]
}
