#!/bin/bash
# ============================================================================
# compile_oh_media_bridge.sh — Build Bionic arm64 liboh_media_bridge.so
# ============================================================================
# Builds static Bionic arm64 FFmpeg (from $OH_ROOT/third_party/ffmpeg with the
# RC-64 binary-seek init patch) out-of-tree, then compiles and links the 7
# media JNI bridge TUs (MediaExtractor, MediaMetadataRetriever, MediaCodec,
# MediaPlayer, ImageReader, AudioDevices, common) into:
#   out/app-bridge/liboh_media_bridge.so
#
# Invoked via: bash build/build_adapter.sh --target=liboh_media_bridge.so
# ============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
BUILD_DIR="$(cd "$SCRIPT_DIR/../.." && pwd)"
source "$BUILD_DIR/config.sh"
source "$BUILD_DIR/inner/oh-kit/shim_env.sh"
source "$BUILD_DIR/inner/oh-kit/exe_crt.sh"

CLEAN=0
for arg in "$@"; do
    case "$arg" in
        --clean) CLEAN=1 ;;
        *) log_error "compile_oh_media_bridge: unknown arg: $arg"; exit 1 ;;
    esac
done

OUT_DIR="$ADAPTER_OUT/app-bridge"
OBJ_DIR="$OUT_DIR/obj-media-bridge"
FF_WORK="$OUT_DIR/ffmpeg-work"
FF_SRC="$FF_WORK/src"
FF_BUILD="$FF_WORK/build"
FF_INST="$FF_WORK/install"
AVC_WORK="$OUT_DIR/avcenc-work"
AVC_LIB="$AVC_WORK/libavcenc.a"
OUT_SO="$OUT_DIR/liboh_media_bridge.so"
MEDIA_DIR="$ADAPTER_ROOT/src/framework/app-bridge/media"
FF_PATCH="$MEDIA_DIR/patches/0001-ffmpeg-ff-seek-frame-binary-init-pos-min-max.patch"

[ "$CLEAN" = "1" ] && rm -rf "$OBJ_DIR" "$FF_WORK" "$AVC_WORK" "$OUT_SO"
mkdir -p "$OBJ_DIR" "$OUT_DIR" "$AVC_WORK"

[ -f "$OUT_DIR/liboh_adapter_bridge.so" ] || {
    log_error "liboh_adapter_bridge.so missing — build --target=liboh_adapter_bridge.so first"
    exit 1
}
for k in liboh_kit_avcodec.so liboh_kit_surface.so liboh_kit_native_image.so liboh_kit_hilog.so liboh_kit_utils.so; do
    [ -f "$SHIM_OUT/$k" ] || { log_error "$k missing — run build_oh_kit.sh first"; exit 1; }
done

# ----------------------------------------------------------------------------
# Step 1: Build static Bionic arm64 FFmpeg out-of-tree from $OH_ROOT/third_party/ffmpeg
# ----------------------------------------------------------------------------
FF_UPSTREAM="${FFMPEG_SRC_DIR:-$OH_ROOT/third_party/ffmpeg}"
if [ ! -f "$FF_INST/lib/libavformat.a" ] || [ ! -f "$FF_INST/lib/libavcodec.a" ]; then
    exe_crt_check
    [ -d "$FF_UPSTREAM" ] || {
        log_error "FFmpeg source missing at $FF_UPSTREAM (set OH_ROOT or FFMPEG_SRC_DIR)"
        exit 1
    }
    log_info "media_bridge: staging FFmpeg from $FF_UPSTREAM"
    rm -rf "$FF_SRC" "$FF_BUILD" "$FF_INST"
    mkdir -p "$FF_SRC" "$FF_BUILD" "$FF_INST"
    rsync -a --exclude='.git' "$FF_UPSTREAM/" "$FF_SRC/"
    chmod +x "$FF_SRC/configure" "$FF_SRC/ffbuild/"*.sh 2>/dev/null || true

    if [ -f "$FF_PATCH" ]; then
        log_info "media_bridge: applying $(basename "$FF_PATCH")"
        if ! patch -d "$FF_SRC" -p1 --dry-run < "$FF_PATCH" >/dev/null 2>&1; then
            log_warn "media_bridge: $(basename "$FF_PATCH") already applied or not needed on this FFmpeg version"
        else
            patch -d "$FF_SRC" -p1 < "$FF_PATCH"
        fi
    fi

    # OH 7.0 third_party/ffmpeg inserts an OH audio codec ID before AV_CODEC_ID_QOA
    # in codec_id.h without updating libavcodec/version.c's exact-equality static_assert.
    if [ -f "$FF_SRC/libavcodec/version.c" ] && grep -q 'AV_CODEC_ID_QOA[[:space:]]*== 86121' "$FF_SRC/libavcodec/version.c"; then
        log_info "media_bridge: relaxing OH fork codec_id static_assert in libavcodec/version.c"
        sed -i 's/AV_CODEC_ID_QOA[[:space:]]*== 86121/AV_CODEC_ID_QOA          >= 86121/' "$FF_SRC/libavcodec/version.c"
    fi

    # Bionic clang wrapper: handles both compile-only (-c/-E/-S/--version) and
    # FFmpeg configure's tiny executable link probes via AOSP Bionic CRT.
    CC_WRAP="$FF_WORK/bionic-cc.sh"
    {
        echo "#!/bin/bash"
        echo "compile_only=0"
        echo 'for a in "$@"; do'
        echo '    case "$a" in -c|-E|-S|--version|-v|-V|-dumpversion) compile_only=1 ;; esac'
        echo 'done'
        echo 'if [ "$compile_only" = "1" ]; then'
        printf '    exec %q ' "$SHIM_CC"
        printf '%q ' "${SHIM_CFLAGS_BASE[@]}"
        echo '"$@"'
        echo 'else'
        printf '    exec %q ' "$SHIM_CC"
        printf '%q ' "${SHIM_CFLAGS_BASE[@]}"
        printf '%q ' "${SHIM_ARCH_LDFLAGS[@]}"
        printf -- '-fuse-ld=lld -nostdlib %q ' "$SHIM_CRTBEGIN_DYN"
        printf -- '"$@" -L%q -L%q -L%q -lz -lc -lm -ldl %q %q\n' \
            "$SHIM_BIONIC_LIBS" "$ADAPTER_OUT/aosp_lib/core" "$ADAPTER_OUT/aosp_lib/spawn" "$SHIM_BUILTINS" "$SHIM_CRTEND_EXE"
        echo 'fi'
    } > "$CC_WRAP"
    chmod +x "$CC_WRAP"

    log_info "media_bridge: configuring static Bionic arm64 FFmpeg"
    (
        cd "$FF_BUILD"
        "$FF_SRC/configure" \
            --prefix="$FF_INST" \
            --target-os=android \
            --arch=aarch64 \
            --cpu=armv8-a \
            --enable-cross-compile \
            --cc="$CC_WRAP" \
            --ar="$SHIM_CLANGBIN/llvm-ar" \
            --nm="$SHIM_NM" \
            --ranlib="$SHIM_CLANGBIN/llvm-ranlib" \
            --strip="$SHIM_STRIP" \
            --extra-cflags="-fPIC -O2 -DANDROID -I$AOSP_ROOT/external/zlib" \
            --enable-static --disable-shared \
            --disable-programs --disable-doc \
            --disable-avdevice --disable-avfilter --disable-postproc \
            --disable-network --disable-vulkan --disable-asm \
            --disable-iconv --disable-v4l2-m2m --enable-zlib \
            --disable-everything \
            --enable-protocol="file,pipe" \
            --enable-demuxer="mov,matroska,mp3,aac,ogg,flac,wav,mpegts,flv,amr,m4v,h264,hevc,adts" \
            --enable-parser="h264,hevc,vp8,vp9,mpeg4video,aac,aac_latm,mpegaudio,opus,vorbis,flac" \
            --enable-bsf="h264_mp4toannexb,hevc_mp4toannexb,aac_adtstoasc,extract_extradata" \
            --enable-decoder="h264,hevc,vp8,vp9,mpeg4,mjpeg,png,aac,aac_latm,mp3,mp3float,opus,vorbis,flac,amrnb,amrwb,pcm_s16le,pcm_s16be,pcm_u8,pcm_f32le,pcm_alaw,pcm_mulaw" \
            --enable-swscale --enable-swresample --enable-pic
        make -j"$(nproc)"
        make install
    )
    log_ok "media_bridge: static FFmpeg built in $FF_INST"
fi

# ----------------------------------------------------------------------------
# Step 1b: Build static Bionic arm64 Ittiam libavcenc from $AOSP_ROOT/external/libavc
# ----------------------------------------------------------------------------
AVC_ROOT="$AOSP_ROOT/external/libavc"
if [ ! -f "$AVC_LIB" ]; then
    [ -d "$AVC_ROOT/encoder" ] || {
        log_error "AOSP libavc source missing at $AVC_ROOT"
        exit 1
    }
    log_info "media_bridge: building static Bionic arm64 libavcenc from $AVC_ROOT"
    rm -rf "$AVC_WORK"
    mkdir -p "$AVC_WORK/obj"
    AVC_SRCS=(
        common/ih264_buf_mgr.c
        common/ih264_cabac_tables.c
        common/ih264_cavlc_tables.c
        common/ih264_chroma_intra_pred_filters.c
        common/ih264_common_tables.c
        common/ih264_deblk_edge_filters.c
        common/ih264_deblk_tables.c
        common/ih264_dpb_mgr.c
        common/ih264_ihadamard_scaling.c
        common/ih264_inter_pred_filters.c
        common/ih264_iquant_itrans_recon.c
        common/ih264_list.c
        common/ih264_luma_intra_pred_filters.c
        common/ih264_mem_fns.c
        common/ih264_padding.c
        common/ih264_resi_trans_quant.c
        common/ih264_trans_data.c
        common/ithread.c
        encoder/ih264e_api.c
        encoder/ih264e_bitstream.c
        encoder/ih264e_cabac.c
        encoder/ih264e_cabac_encode.c
        encoder/ih264e_cabac_init.c
        encoder/ih264e_cavlc.c
        encoder/ih264e_core_coding.c
        encoder/ih264e_deblk.c
        encoder/ih264e_encode.c
        encoder/ih264e_encode_header.c
        encoder/ih264e_fmt_conv.c
        encoder/ih264e_function_selector_generic.c
        encoder/ih264e_globals.c
        encoder/ih264e_half_pel.c
        encoder/ih264e_intra_modes_eval.c
        encoder/ih264e_mc.c
        encoder/ih264e_me.c
        encoder/ih264e_modify_frm_rate.c
        encoder/ih264e_process.c
        encoder/ih264e_rate_control.c
        encoder/ih264e_rc_mem_interface.c
        encoder/ih264e_sei.c
        encoder/ih264e_time_stamp.c
        encoder/ih264e_utils.c
        encoder/ih264e_version.c
        encoder/ime.c
        encoder/ime_distortion_metrics.c
        encoder/irc_bit_allocation.c
        encoder/irc_cbr_buffer_control.c
        encoder/irc_est_sad.c
        encoder/irc_fixed_point_error_bits.c
        encoder/irc_frame_info_collector.c
        encoder/irc_mb_model_based.c
        encoder/irc_picture_type.c
        encoder/irc_rate_control_api.c
        encoder/irc_rd_model.c
        encoder/irc_vbr_storage_vbv.c
        encoder/irc_vbr_str_prms.c
        encoder/psnr.c
        encoder/arm/ih264e_function_selector.c
        encoder/arm/ih264e_function_selector_av8.c
        common/armv8/ih264_deblk_chroma_av8.s
        common/armv8/ih264_deblk_luma_av8.s
        common/armv8/ih264_ihadamard_scaling_av8.s
        common/armv8/ih264_inter_pred_chroma_av8.s
        common/armv8/ih264_inter_pred_filters_luma_horz_av8.s
        common/armv8/ih264_inter_pred_filters_luma_vert_av8.s
        common/armv8/ih264_inter_pred_luma_copy_av8.s
        common/armv8/ih264_intra_pred_chroma_av8.s
        common/armv8/ih264_intra_pred_luma_16x16_av8.s
        common/armv8/ih264_intra_pred_luma_4x4_av8.s
        common/armv8/ih264_intra_pred_luma_8x8_av8.s
        common/armv8/ih264_iquant_itrans_recon_av8.s
        common/armv8/ih264_iquant_itrans_recon_dc_av8.s
        common/armv8/ih264_mem_fns_neon_av8.s
        common/armv8/ih264_padding_neon_av8.s
        common/armv8/ih264_resi_trans_quant_av8.s
        encoder/armv8/ih264e_evaluate_intra16x16_modes_av8.s
        encoder/armv8/ih264e_evaluate_intra_chroma_modes_av8.s
        encoder/armv8/ih264e_half_pel_av8.s
        encoder/armv8/ime_distortion_metrics_av8.s
    )
    AVC_CFLAGS=(
        "${SHIM_CFLAGS_BASE[@]}"
        -fPIC -O3 -DNDEBUG -UHP_PL -DN_MB_ENABLE -DARMV8 -DARM
        -Wno-constant-conversion -Wno-unused-variable -Wno-unused-function
        -I"$AVC_ROOT/common"
        -I"$AVC_ROOT/encoder"
        -I"$AVC_ROOT/common/arm"
        -I"$AVC_ROOT/common/armv8"
        -I"$AVC_ROOT/encoder/arm"
        -I"$AVC_ROOT/encoder/armv8"
    )
    AVC_OBJS=()
    for rel in "${AVC_SRCS[@]}"; do
        obj="$AVC_WORK/obj/$(echo "$rel" | tr '/' '_').o"
        "$SHIM_CC" "${AVC_CFLAGS[@]}" -c "$AVC_ROOT/$rel" -o "$obj" &
        AVC_OBJS+=("$obj")
    done
    wait
    "$SHIM_CLANGBIN/llvm-ar" rcs "$AVC_LIB" "${AVC_OBJS[@]}"
    log_ok "media_bridge: static libavcenc built at $AVC_LIB"
fi

# ----------------------------------------------------------------------------
# Step 2: Compile the 8 media JNI bridge TUs
# ----------------------------------------------------------------------------
SRCS=(
    "$MEDIA_DIR/jni/oh_media_bridge_common.cpp"
    "$MEDIA_DIR/jni/oh_media_extractor.cpp"
    "$MEDIA_DIR/jni/oh_media_metadata_retriever.cpp"
    "$MEDIA_DIR/jni/oh_avc_encoder.cpp"
    "$MEDIA_DIR/jni/oh_media_codec.cpp"
    "$MEDIA_DIR/jni/oh_media_player.cpp"
    "$MEDIA_DIR/jni/oh_sound_pool.cpp"
    "$MEDIA_DIR/jni/oh_image_reader.cpp"
    "$MEDIA_DIR/jni/oh_audio_devices.cpp"
)

SFS="$SHIM_OUT/src-surface"
NIS="$SHIM_OUT/src-native_image"
AVS="$SHIM_OUT/src-avcodec"

INC_FLAGS=(
    -I"$MEDIA_DIR/jni"
    -I"$FF_INST/include"
    -I"$AVC_ROOT/common"
    -I"$AVC_ROOT/encoder"
    -I"$AOSP_ROOT/libnativehelper/include_jni"
    -I"$AOSP_ROOT/system/logging/liblog/include"
    -I"$AOSP_ROOT/frameworks/native/libs/nativewindow/include"
    -I"$AOSP_ROOT/frameworks/native/libs/nativebase/include"
    -I"$AOSP_ROOT/frameworks/native/libs/arect/include"
    -I"$AOSP_ROOT/frameworks/native/include"
    -I"$AOSP_ROOT/frameworks/av/media/ndk/include"
    -I"$ADAPTER_ROOT/src/framework/app-bridge/core/include"
    -I"$ADAPTER_ROOT/src/framework/app-bridge/core/jni"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/cutils/pristine/commonlibrary/c_utils/base/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/hilog/pristine/base/hiviewdfx/hilog/interfaces/native/innerkits/include"
    -I"$SFS/foundation/graphic/graphic_surface/interfaces/inner_api/surface"
    -I"$SFS/foundation/graphic/graphic_surface/interfaces/inner_api/common"
    -I"$SFS/foundation/graphic/graphic_surface/interfaces/inner_api/buffer_handle"
    -I"$SFS/foundation/graphic/graphic_surface/surface/include"
    -I"$NIS/foundation/graphic/graphic_2d/interfaces/inner_api/surface"
    -I"$AVS/foundation/multimedia/av_codec/interfaces/kits/c"
    -I"$AVS/foundation/multimedia/media_foundation/interface/kits/c"
)

OBJS=()
for s in "${SRCS[@]}"; do
    base="$(basename "$s" .cpp)"
    obj="$OBJ_DIR/$base.o"
    log_info "media_bridge: CC $base.cpp"
    "$SHIM_CXX" "${SHIM_CXXFLAGS_BASE[@]}" "${INC_FLAGS[@]}" \
        -fPIC -O2 -std=c++17 \
        -c "$s" -o "$obj"
    OBJS+=("$obj")
done

# ----------------------------------------------------------------------------
# Step 3: Link liboh_media_bridge.so (exclude FFmpeg archive symbols from dynsym)
# ----------------------------------------------------------------------------
LIB_DIRS=(
    -L"$OUT_DIR"
    -L"$SHIM_OUT"
    -L"$SHIM_BIONIC_LIBS"
    -L"$ADAPTER_OUT/aosp_lib/core"
    -L"$ADAPTER_OUT/aosp_lib/base"
    -L"$ADAPTER_OUT/aosp_lib/graphics"
    -L"$ADAPTER_OUT/aosp_lib/runtime"
    -L"$ADAPTER_OUT/aosp_lib/ndk"
    -L"$ADAPTER_OUT/aosp_lib/spawn"
)

log_info "media_bridge: linking liboh_media_bridge.so"
"$SHIM_CXX" "${SHIM_ARCHFLAGS[@]}" "${SHIM_ARCH_LDFLAGS[@]}" \
    -shared -nostdlib \
    -Wl,-soname,liboh_media_bridge.so \
    -Wl,--exclude-libs,ALL \
    -Wl,--no-undefined -Wl,-z,defs \
    -Wl,--gc-sections -Wl,--hash-style=both \
    -Wl,--as-needed \
    "${LIB_DIRS[@]}" \
    "$SHIM_CRTBEGIN" \
    "${OBJS[@]}" \
    "$FF_INST/lib/libavformat.a" \
    "$FF_INST/lib/libavcodec.a" \
    "$FF_INST/lib/libswscale.a" \
    "$FF_INST/lib/libswresample.a" \
    "$FF_INST/lib/libavutil.a" \
    "$AVC_LIB" \
    -loh_kit_avcodec -loh_kit_surface -loh_kit_native_image \
    -loh_kit_hilog -loh_kit_utils -loh_adapter_bridge \
    -landroid_runtime -landroid -lmediandk -lnativewindow \
    -llog -lz -lc++ -lm -ldl -lc \
    "$SHIM_BUILTINS" ${SHIM_UNWIND:+"$SHIM_UNWIND"} \
    "$SHIM_CRTEND" \
    -o "$OUT_SO"

"$SHIM_STRIP" --strip-unneeded "$OUT_SO"

nm_out=$("$SHIM_NM" -D --defined-only "$OUT_SO")
printf '%s\n' "$nm_out" | grep -q ' T JNI_OnLoad$' || {
    log_error "media_bridge: JNI_OnLoad not exported!"
    exit 1
}

# Bionic-only DT_NEEDED closure gate
bad=0
needed=$(set -o pipefail; "$SHIM_READELF" -d "$OUT_SO" | awk '/NEEDED/{gsub(/[\[\]]/,"",$NF); print $NF}')
for n in $needed; do
    case "$n" in
        libc.so|libm.so|libdl.so|libc++.so|liblog.so|libz.so|libandroid.so|libandroid_runtime.so|libmediandk.so|libnativewindow.so|liboh_adapter_bridge.so) ;;
        liboh_kit_*.so) ;;
        *) log_error "closure: forbidden DT_NEEDED '$n' in liboh_media_bridge.so"; bad=1 ;;
    esac
done
echo "DT_NEEDED: $needed"
[ "$bad" -eq 0 ] || exit 1
log_ok "liboh_media_bridge.so: $(stat -c%s "$OUT_SO") bytes, md5 $(md5sum "$OUT_SO" | awk '{print $1}')"
