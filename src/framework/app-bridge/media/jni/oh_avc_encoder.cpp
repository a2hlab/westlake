/*
 * oh_avc_encoder.cpp — AOSP Ittiam libavcenc (ih264e) H.264 encoder wrapper.
 */

#include "oh_avc_encoder.h"
#include "oh_media_bridge_common.h"

#include <algorithm>
#include <cstdlib>
#include <cstring>

extern "C" {
#include "ih264_typedefs.h"
#include "ih264e.h"
#include "ih264e_error.h"
}

namespace oh_media {

namespace {

constexpr const char* kEncTag = "OH_AvcEnc";
constexpr int kColorFmtYuv420Planar = 19;
constexpr int kColorFmtYuv420SemiPlanar = 21;

void* alignedAlloc(size_t alignment, size_t size) {
    if (alignment < sizeof(void*)) alignment = sizeof(void*);
    if ((alignment & (alignment - 1)) != 0) {
        size_t p = sizeof(void*);
        while (p < alignment) p <<= 1;
        alignment = p;
    }
    if (size == 0) size = 1;
    void* ptr = nullptr;
    if (posix_memalign(&ptr, alignment, size) != 0) return nullptr;
    memset(ptr, 0, size);
    return ptr;
}

int alignUp(int v, int a) {
    return (v + a - 1) & ~(a - 1);
}

bool setEncMode(iv_obj_t* ctx, IVE_ENC_MODE_T mode) {
    ive_ctl_set_enc_mode_ip_t ip{};
    ive_ctl_set_enc_mode_op_t op{};
    ip.e_cmd = IVE_CMD_VIDEO_CTL;
    ip.e_sub_cmd = IVE_CMD_CTL_SET_ENC_MODE;
    ip.e_enc_mode = mode;
    ip.u4_timestamp_high = static_cast<UWORD32>(-1);
    ip.u4_timestamp_low = static_cast<UWORD32>(-1);
    ip.u4_size = sizeof(ip);
    op.u4_size = sizeof(op);
    return ih264e_api_function(ctx, &ip, &op) == IV_SUCCESS;
}

bool setFrameType(iv_obj_t* ctx, IV_PICTURE_CODING_TYPE_T ft) {
    ive_ctl_set_frame_type_ip_t ip{};
    ive_ctl_set_frame_type_op_t op{};
    ip.e_cmd = IVE_CMD_VIDEO_CTL;
    ip.e_sub_cmd = IVE_CMD_CTL_SET_FRAMETYPE;
    ip.e_frame_type = ft;
    ip.u4_timestamp_high = static_cast<UWORD32>(-1);
    ip.u4_timestamp_low = static_cast<UWORD32>(-1);
    ip.u4_size = sizeof(ip);
    op.u4_size = sizeof(op);
    return ih264e_api_function(ctx, &ip, &op) == IV_SUCCESS;
}

}  // namespace

AvcSoftEncoder::AvcSoftEncoder() = default;

AvcSoftEncoder::~AvcSoftEncoder() {
    release();
}

void AvcSoftEncoder::release() {
    if (codecCtx_ != nullptr && memRecords_ != nullptr) {
        auto* ctx = static_cast<iv_obj_t*>(codecCtx_);
        auto* recs = static_cast<iv_mem_rec_t*>(memRecords_);
        iv_retrieve_mem_rec_ip_t ip{};
        iv_retrieve_mem_rec_op_t op{};
        ip.u4_size = sizeof(ip);
        op.u4_size = sizeof(op);
        ip.e_cmd = IV_CMD_RETRIEVE_MEMREC;
        ip.ps_mem_rec = recs;
        if (ih264e_api_function(ctx, &ip, &op) == IV_SUCCESS) {
            for (size_t i = 0; i < op.u4_num_mem_rec_filled; ++i) {
                free(recs[i].pv_base);
                recs[i].pv_base = nullptr;
            }
        } else {
            for (size_t i = 0; i < numMemRecords_; ++i) {
                free(recs[i].pv_base);
                recs[i].pv_base = nullptr;
            }
        }
    } else if (memRecords_ != nullptr) {
        auto* recs = static_cast<iv_mem_rec_t*>(memRecords_);
        for (size_t i = 0; i < numMemRecords_; ++i) {
            free(recs[i].pv_base);
        }
    }
    free(memRecords_);
    memRecords_ = nullptr;
    codecCtx_ = nullptr;
    numMemRecords_ = 0;
    initialized_ = false;
    headerAnnexB_.clear();
    csd0_.clear();
    csd1_.clear();
}

bool AvcSoftEncoder::init(int width, int height, int bitrate, int fps,
                          int iFrameIntervalSec, int colorFormat,
                          int stride, int sliceHeight) {
    release();

    width_ = std::clamp(width & ~1, 16, 1920);
    height_ = std::clamp(height & ~1, 16, 1920);
    stride_ = (stride >= width_) ? stride : width_;
    sliceHeight_ = (sliceHeight >= height_) ? sliceHeight : height_;
    fps_ = std::clamp(fps > 0 ? fps : 30, 1, 60);
    bitrate_ = std::clamp(bitrate > 0 ? bitrate : std::max(400000, width_ * height_ * 4),
                          64000, 50000000);
    int ifi = (iFrameIntervalSec > 0) ? iFrameIntervalSec : 1;
    gop_ = std::clamp(fps_ * ifi, 1, 600);
    colorFormat_ = colorFormat;
    syncRequested_ = false;

    const int maxW = alignUp(width_, 16);
    const int maxH = alignUp(height_, 16);

    // 1. Query memory record count.
    iv_num_mem_rec_ip_t numIp{};
    iv_num_mem_rec_op_t numOp{};
    numIp.u4_size = sizeof(numIp);
    numOp.u4_size = sizeof(numOp);
    numIp.e_cmd = IV_CMD_GET_NUM_MEM_REC;
    if (ih264e_api_function(nullptr, &numIp, &numOp) != IV_SUCCESS || numOp.u4_num_mem_rec == 0) {
        MBLOGE(kEncTag, "IV_CMD_GET_NUM_MEM_REC failed: 0x%x", numOp.u4_error_code);
        return false;
    }

    numMemRecords_ = numOp.u4_num_mem_rec;
    auto* recs = static_cast<iv_mem_rec_t*>(calloc(numMemRecords_, sizeof(iv_mem_rec_t)));
    if (!recs) return false;
    memRecords_ = recs;
    for (size_t i = 0; i < numMemRecords_; ++i) {
        recs[i].u4_size = sizeof(iv_mem_rec_t);
        recs[i].e_mem_type = IV_NA_MEM_TYPE;
    }

    // 2. Fill memory record requirements.
    ih264e_fill_mem_rec_ip_t fillIp{};
    ih264e_fill_mem_rec_op_t fillOp{};
    fillIp.s_ive_ip.u4_size = sizeof(fillIp);
    fillOp.s_ive_op.u4_size = sizeof(fillOp);
    fillIp.s_ive_ip.e_cmd = IV_CMD_FILL_NUM_MEM_REC;
    fillIp.s_ive_ip.ps_mem_rec = recs;
    fillIp.s_ive_ip.u4_num_mem_rec = static_cast<UWORD32>(numMemRecords_);
    fillIp.s_ive_ip.u4_max_wd = static_cast<UWORD32>(maxW);
    fillIp.s_ive_ip.u4_max_ht = static_cast<UWORD32>(maxH);
    fillIp.s_ive_ip.u4_max_level = 41;
    fillIp.s_ive_ip.e_color_format = IV_YUV_420P;
    fillIp.s_ive_ip.u4_max_ref_cnt = 2;
    fillIp.s_ive_ip.u4_max_reorder_cnt = 0;
    fillIp.s_ive_ip.u4_max_srch_rng_x = 256;
    fillIp.s_ive_ip.u4_max_srch_rng_y = 256;
    fillIp.s_ive_ip.u4_keep_threads_active = 0;
    if (ih264e_api_function(nullptr, &fillIp, &fillOp) != IV_SUCCESS) {
        MBLOGE(kEncTag, "IV_CMD_FILL_NUM_MEM_REC failed: 0x%x", fillOp.s_ive_op.u4_error_code);
        release();
        return false;
    }

    // 3. Allocate aligned memory records.
    for (size_t i = 0; i < numMemRecords_; ++i) {
        recs[i].pv_base = alignedAlloc(recs[i].u4_mem_alignment, recs[i].u4_mem_size);
        if (!recs[i].pv_base) {
            MBLOGE(kEncTag, "alignedAlloc failed for memrec %zu (%u bytes)", i, recs[i].u4_mem_size);
            release();
            return false;
        }
    }

    // 4. Initialize encoder instance.
    auto* ctx = static_cast<iv_obj_t*>(recs[0].pv_base);
    ctx->u4_size = sizeof(iv_obj_t);
    ctx->pv_fxns = reinterpret_cast<void*>(ih264e_api_function);

    ih264e_init_ip_t initIp{};
    ih264e_init_op_t initOp{};
    auto* pi = &initIp.s_ive_ip;
    auto* po = &initOp.s_ive_op;
    pi->u4_size = sizeof(initIp);
    po->u4_size = sizeof(initOp);
    pi->e_cmd = IV_CMD_INIT;
    pi->u4_num_mem_rec = static_cast<UWORD32>(numMemRecords_);
    pi->ps_mem_rec = recs;
    pi->u4_max_wd = static_cast<UWORD32>(maxW);
    pi->u4_max_ht = static_cast<UWORD32>(maxH);
    pi->u4_max_ref_cnt = 2;
    pi->u4_max_reorder_cnt = 0;
    pi->u4_max_level = 41;
    pi->e_inp_color_fmt = IV_YUV_420P;
    pi->u4_enable_recon = 0;
    pi->e_rc_mode = IVE_RC_STORAGE;
    pi->e_recon_color_fmt = IV_YUV_420P;
    pi->u4_max_framerate = 120000;
    pi->u4_max_bitrate = 240000000;
    pi->u4_num_bframes = 0;
    pi->e_content_type = IV_PROGRESSIVE;
    pi->u4_max_srch_rng_x = 256;
    pi->u4_max_srch_rng_y = 256;
    pi->e_slice_mode = IVE_SLICE_MODE_NONE;
    pi->u4_slice_param = 256;
#if defined(__aarch64__)
    pi->e_arch = ARCH_ARM_V8_NEON;
#else
    pi->e_arch = ARCH_ARM_NONEON;
#endif
    pi->e_soc = SOC_GENERIC;
    pi->u4_keep_threads_active = 0;

    if (ih264e_api_function(ctx, &initIp, &initOp) != IV_SUCCESS) {
        MBLOGE(kEncTag, "IV_CMD_INIT failed: 0x%x", po->u4_error_code);
        release();
        return false;
    }
    codecCtx_ = ctx;

    // 5. Configure runtime control parameters (exact C2SoftAvcEnc sequence).
    {
        ive_ctl_set_num_cores_ip_t ip{};
        ive_ctl_set_num_cores_op_t op{};
        ip.e_cmd = IVE_CMD_VIDEO_CTL;
        ip.e_sub_cmd = IVE_CMD_CTL_SET_NUM_CORES;
        ip.u4_num_cores = 2;
        ip.u4_timestamp_high = static_cast<UWORD32>(-1);
        ip.u4_timestamp_low = static_cast<UWORD32>(-1);
        ip.u4_size = sizeof(ip);
        op.u4_size = sizeof(op);
        if (ih264e_api_function(ctx, &ip, &op) != IV_SUCCESS) {
            MBLOGE(kEncTag, "SET_NUM_CORES failed: 0x%x", op.u4_error_code);
            release();
            return false;
        }
    }
    {
        ive_ctl_set_dimensions_ip_t ip{};
        ive_ctl_set_dimensions_op_t op{};
        ip.e_cmd = IVE_CMD_VIDEO_CTL;
        ip.e_sub_cmd = IVE_CMD_CTL_SET_DIMENSIONS;
        ip.u4_wd = static_cast<UWORD32>(width_);
        ip.u4_ht = static_cast<UWORD32>(height_);
        ip.u4_timestamp_high = static_cast<UWORD32>(-1);
        ip.u4_timestamp_low = static_cast<UWORD32>(-1);
        ip.u4_size = sizeof(ip);
        op.u4_size = sizeof(op);
        if (ih264e_api_function(ctx, &ip, &op) != IV_SUCCESS) {
            MBLOGE(kEncTag, "SET_DIMENSIONS failed: 0x%x", op.u4_error_code);
            release();
            return false;
        }
    }
    {
        ive_ctl_set_frame_rate_ip_t ip{};
        ive_ctl_set_frame_rate_op_t op{};
        ip.e_cmd = IVE_CMD_VIDEO_CTL;
        ip.e_sub_cmd = IVE_CMD_CTL_SET_FRAMERATE;
        ip.u4_src_frame_rate = static_cast<UWORD32>(fps_);
        ip.u4_tgt_frame_rate = static_cast<UWORD32>(fps_);
        ip.u4_timestamp_high = static_cast<UWORD32>(-1);
        ip.u4_timestamp_low = static_cast<UWORD32>(-1);
        ip.u4_size = sizeof(ip);
        op.u4_size = sizeof(op);
        if (ih264e_api_function(ctx, &ip, &op) != IV_SUCCESS) {
            MBLOGE(kEncTag, "SET_FRAMERATE failed: 0x%x", op.u4_error_code);
            release();
            return false;
        }
    }
    {
        ive_ctl_set_ipe_params_ip_t ip{};
        ive_ctl_set_ipe_params_op_t op{};
        ip.e_cmd = IVE_CMD_VIDEO_CTL;
        ip.e_sub_cmd = IVE_CMD_CTL_SET_IPE_PARAMS;
        ip.u4_enable_intra_4x4 = 0;
        ip.u4_enc_speed_preset = IVE_NORMAL;
        ip.u4_constrained_intra_pred = 0;
        ip.u4_timestamp_high = static_cast<UWORD32>(-1);
        ip.u4_timestamp_low = static_cast<UWORD32>(-1);
        ip.u4_size = sizeof(ip);
        op.u4_size = sizeof(op);
        if (ih264e_api_function(ctx, &ip, &op) != IV_SUCCESS) {
            MBLOGE(kEncTag, "SET_IPE_PARAMS failed: 0x%x", op.u4_error_code);
            release();
            return false;
        }
    }
    {
        ive_ctl_set_bitrate_ip_t ip{};
        ive_ctl_set_bitrate_op_t op{};
        ip.e_cmd = IVE_CMD_VIDEO_CTL;
        ip.e_sub_cmd = IVE_CMD_CTL_SET_BITRATE;
        ip.u4_target_bitrate = static_cast<UWORD32>(bitrate_);
        ip.u4_timestamp_high = static_cast<UWORD32>(-1);
        ip.u4_timestamp_low = static_cast<UWORD32>(-1);
        ip.u4_size = sizeof(ip);
        op.u4_size = sizeof(op);
        if (ih264e_api_function(ctx, &ip, &op) != IV_SUCCESS) {
            MBLOGE(kEncTag, "SET_BITRATE failed: 0x%x", op.u4_error_code);
            release();
            return false;
        }
    }
    {
        ive_ctl_set_qp_ip_t ip{};
        ive_ctl_set_qp_op_t op{};
        ip.e_cmd = IVE_CMD_VIDEO_CTL;
        ip.e_sub_cmd = IVE_CMD_CTL_SET_QP;
        ip.u4_i_qp = 22;
        ip.u4_i_qp_min = 10;
        ip.u4_i_qp_max = 40;
        ip.u4_p_qp = 28;
        ip.u4_p_qp_min = 10;
        ip.u4_p_qp_max = 40;
        ip.u4_b_qp = 22;
        ip.u4_b_qp_min = 10;
        ip.u4_b_qp_max = 40;
        ip.u4_timestamp_high = static_cast<UWORD32>(-1);
        ip.u4_timestamp_low = static_cast<UWORD32>(-1);
        ip.u4_size = sizeof(ip);
        op.u4_size = sizeof(op);
        if (ih264e_api_function(ctx, &ip, &op) != IV_SUCCESS) {
            MBLOGE(kEncTag, "SET_QP failed: 0x%x", op.u4_error_code);
            release();
            return false;
        }
    }
    {
        ive_ctl_set_air_params_ip_t ip{};
        ive_ctl_set_air_params_op_t op{};
        ip.e_cmd = IVE_CMD_VIDEO_CTL;
        ip.e_sub_cmd = IVE_CMD_CTL_SET_AIR_PARAMS;
        ip.e_air_mode = IVE_AIR_MODE_NONE;
        ip.u4_air_refresh_period = 0;
        ip.u4_timestamp_high = static_cast<UWORD32>(-1);
        ip.u4_timestamp_low = static_cast<UWORD32>(-1);
        ip.u4_size = sizeof(ip);
        op.u4_size = sizeof(op);
        ih264e_api_function(ctx, &ip, &op);
    }
    {
        ive_ctl_set_vbv_params_ip_t ip{};
        ive_ctl_set_vbv_params_op_t op{};
        ip.e_cmd = IVE_CMD_VIDEO_CTL;
        ip.e_sub_cmd = IVE_CMD_CTL_SET_VBV_PARAMS;
        ip.u4_vbv_buf_size = 0;
        ip.u4_vbv_buffer_delay = 1000;
        ip.u4_timestamp_high = static_cast<UWORD32>(-1);
        ip.u4_timestamp_low = static_cast<UWORD32>(-1);
        ip.u4_size = sizeof(ip);
        op.u4_size = sizeof(op);
        ih264e_api_function(ctx, &ip, &op);
    }
    {
        ive_ctl_set_me_params_ip_t ip{};
        ive_ctl_set_me_params_op_t op{};
        ip.e_cmd = IVE_CMD_VIDEO_CTL;
        ip.e_sub_cmd = IVE_CMD_CTL_SET_ME_PARAMS;
        ip.u4_enable_fast_sad = 0;
        ip.u4_enable_alt_ref = 0;
        ip.u4_enable_hpel = 1;
        ip.u4_enable_qpel = 0;
        ip.u4_me_speed_preset = 100;
        ip.u4_srch_rng_x = 48;
        ip.u4_srch_rng_y = 48;
        ip.u4_timestamp_high = static_cast<UWORD32>(-1);
        ip.u4_timestamp_low = static_cast<UWORD32>(-1);
        ip.u4_size = sizeof(ip);
        op.u4_size = sizeof(op);
        ih264e_api_function(ctx, &ip, &op);
    }
    {
        ive_ctl_set_gop_params_ip_t ip{};
        ive_ctl_set_gop_params_op_t op{};
        ip.e_cmd = IVE_CMD_VIDEO_CTL;
        ip.e_sub_cmd = IVE_CMD_CTL_SET_GOP_PARAMS;
        ip.u4_i_frm_interval = static_cast<UWORD32>(gop_);
        ip.u4_idr_frm_interval = static_cast<UWORD32>(gop_);
        ip.u4_timestamp_high = static_cast<UWORD32>(-1);
        ip.u4_timestamp_low = static_cast<UWORD32>(-1);
        ip.u4_size = sizeof(ip);
        op.u4_size = sizeof(op);
        ih264e_api_function(ctx, &ip, &op);
    }
    {
        ive_ctl_set_deblock_params_ip_t ip{};
        ive_ctl_set_deblock_params_op_t op{};
        ip.e_cmd = IVE_CMD_VIDEO_CTL;
        ip.e_sub_cmd = IVE_CMD_CTL_SET_DEBLOCK_PARAMS;
        ip.u4_disable_deblock_level = 0;
        ip.u4_timestamp_high = static_cast<UWORD32>(-1);
        ip.u4_timestamp_low = static_cast<UWORD32>(-1);
        ip.u4_size = sizeof(ip);
        op.u4_size = sizeof(op);
        ih264e_api_function(ctx, &ip, &op);
    }
    {
        ive_ctl_set_profile_params_ip_t ip{};
        ive_ctl_set_profile_params_op_t op{};
        ip.e_cmd = IVE_CMD_VIDEO_CTL;
        ip.e_sub_cmd = IVE_CMD_CTL_SET_PROFILE_PARAMS;
        ip.e_profile = IV_PROFILE_BASE;
        ip.u4_entropy_coding_mode = 0;
        ip.u4_timestamp_high = static_cast<UWORD32>(-1);
        ip.u4_timestamp_low = static_cast<UWORD32>(-1);
        ip.u4_size = sizeof(ip);
        op.u4_size = sizeof(op);
        ih264e_api_function(ctx, &ip, &op);
    }

    yuvScratch_.resize(static_cast<size_t>(width_) * height_ * 3 / 2);
    outScratch_.resize(std::max<size_t>(262144, static_cast<size_t>(width_) * height_ * 2));

    if (!extractHeader()) {
        release();
        return false;
    }

    if (!setEncMode(ctx, IVE_ENC_MODE_PICTURE)) {
        MBLOGE(kEncTag, "SET_ENC_MODE(PICTURE) failed");
        release();
        return false;
    }
    setFrameType(ctx, IV_IDR_FRAME);

    initialized_ = true;
    MBLOGI(kEncTag, "ih264e initialized %dx%d br=%d fps=%d gop=%d csd=%zu (sps=%zu pps=%zu)",
           width_, height_, bitrate_, fps_, gop_,
           headerAnnexB_.size(), csd0_.size(), csd1_.size());
    return true;
}

bool AvcSoftEncoder::extractHeader() {
    auto* ctx = static_cast<iv_obj_t*>(codecCtx_);
    if (!setEncMode(ctx, IVE_ENC_MODE_HEADER)) {
        MBLOGE(kEncTag, "SET_ENC_MODE(HEADER) failed");
        return false;
    }
    ih264e_video_encode_ip_t ip{};
    ih264e_video_encode_op_t op{};
    auto* pe = &ip.s_ive_ip;
    auto* po = &op.s_ive_op;
    pe->u4_size = sizeof(ive_video_encode_ip_t);
    po->u4_size = sizeof(ive_video_encode_op_t);
    pe->e_cmd = IVE_CMD_VIDEO_ENCODE;
    pe->s_inp_buf.u4_size = sizeof(iv_raw_buf_t);
    pe->s_inp_buf.e_color_fmt = IV_YUV_420P;
    pe->s_out_buf.pv_buf = outScratch_.data();
    pe->s_out_buf.u4_bufsize = static_cast<UWORD32>(outScratch_.size());
    if (ih264e_api_function(ctx, &ip, &op) != IV_SUCCESS || po->s_out_buf.u4_bytes == 0) {
        MBLOGE(kEncTag, "Header encode failed: err=0x%x bytes=%u",
               po->u4_error_code, po->s_out_buf.u4_bytes);
        return false;
    }
    headerAnnexB_.assign(outScratch_.data(), outScratch_.data() + po->s_out_buf.u4_bytes);
    splitSpsPps(headerAnnexB_.data(), headerAnnexB_.size());
    return true;
}

void AvcSoftEncoder::splitSpsPps(const uint8_t* data, size_t len) {
    csd0_.clear();
    csd1_.clear();
    // Locate 00 00 00 01 Annex-B NAL unit boundaries.
    std::vector<size_t> starts;
    for (size_t i = 0; i + 4 < len; ++i) {
        if (data[i] == 0 && data[i + 1] == 0 && data[i + 2] == 0 && data[i + 3] == 1) {
            starts.push_back(i);
            i += 3;
        }
    }
    for (size_t k = 0; k < starts.size(); ++k) {
        size_t s = starts[k];
        size_t e = (k + 1 < starts.size()) ? starts[k + 1] : len;
        if (s + 4 >= e) continue;
        uint8_t nalType = data[s + 4] & 0x1F;
        if (nalType == 7 && csd0_.empty()) {
            csd0_.assign(data + s, data + e);
        } else if (nalType == 8 && csd1_.empty()) {
            csd1_.assign(data + s, data + e);
        }
    }
    if (csd0_.empty() && len > 0) {
        csd0_.assign(data, data + len);
    }
}

void AvcSoftEncoder::requestSyncFrame() {
    syncRequested_ = true;
}

void AvcSoftEncoder::setBitrate(int bitrate) {
    if (!initialized_ || !codecCtx_ || bitrate <= 0) return;
    bitrate_ = std::clamp(bitrate, 64000, 50000000);
    auto* ctx = static_cast<iv_obj_t*>(codecCtx_);
    ive_ctl_set_bitrate_ip_t ip{};
    ive_ctl_set_bitrate_op_t op{};
    ip.e_cmd = IVE_CMD_VIDEO_CTL;
    ip.e_sub_cmd = IVE_CMD_CTL_SET_BITRATE;
    ip.u4_target_bitrate = static_cast<UWORD32>(bitrate_);
    ip.u4_timestamp_high = static_cast<UWORD32>(-1);
    ip.u4_timestamp_low = static_cast<UWORD32>(-1);
    ip.u4_size = sizeof(ip);
    op.u4_size = sizeof(op);
    ih264e_api_function(ctx, &ip, &op);
}

bool AvcSoftEncoder::encodeFrame(const uint8_t* data, size_t len, int64_t ptsUs,
                                 std::vector<AvcEncodedPacket>& outPackets) {
    if (!initialized_ || !codecCtx_ || !data || len == 0) return false;
    auto* ctx = static_cast<iv_obj_t*>(codecCtx_);

    if (syncRequested_) {
        syncRequested_ = false;
        setFrameType(ctx, IV_IDR_FRAME);
    }

    const size_t ySize = static_cast<size_t>(width_) * height_;
    const size_t uvSize = ySize / 4;
    const size_t minFrame = ySize + 2 * uvSize;

    uint8_t* dstY = yuvScratch_.data();
    uint8_t* dstU = dstY + ySize;
    uint8_t* dstV = dstU + uvSize;

    // Copy input into tight I420 layout (deinterleaving NV12 when COLOR_FormatYUV420SemiPlanar).
    const size_t srcYPlane = static_cast<size_t>(stride_) * sliceHeight_;
    if (stride_ == width_ && sliceHeight_ == height_ && len >= minFrame) {
        memcpy(dstY, data, ySize);
        if (colorFormat_ == kColorFmtYuv420SemiPlanar) {
            const uint8_t* uv = data + ySize;
            for (size_t i = 0; i < uvSize; ++i) {
                dstU[i] = uv[2 * i];
                dstV[i] = uv[2 * i + 1];
            }
        } else {
            memcpy(dstU, data + ySize, uvSize);
            memcpy(dstV, data + ySize + uvSize, uvSize);
        }
    } else if (len >= srcYPlane + (srcYPlane / 2)) {
        for (int r = 0; r < height_; ++r) {
            memcpy(dstY + static_cast<size_t>(r) * width_,
                   data + static_cast<size_t>(r) * stride_, width_);
        }
        const int uvW = width_ / 2;
        const int uvH = height_ / 2;
        if (colorFormat_ == kColorFmtYuv420SemiPlanar) {
            const uint8_t* uvBase = data + srcYPlane;
            for (int r = 0; r < uvH; ++r) {
                const uint8_t* row = uvBase + static_cast<size_t>(r) * stride_;
                for (int c = 0; c < uvW; ++c) {
                    dstU[static_cast<size_t>(r) * uvW + c] = row[2 * c];
                    dstV[static_cast<size_t>(r) * uvW + c] = row[2 * c + 1];
                }
            }
        } else {
            const int srcUvStride = stride_ / 2;
            const size_t srcUvPlane = static_cast<size_t>(srcUvStride) * (sliceHeight_ / 2);
            const uint8_t* uBase = data + srcYPlane;
            const uint8_t* vBase = uBase + srcUvPlane;
            for (int r = 0; r < uvH; ++r) {
                memcpy(dstU + static_cast<size_t>(r) * uvW,
                       uBase + static_cast<size_t>(r) * srcUvStride, uvW);
                memcpy(dstV + static_cast<size_t>(r) * uvW,
                       vBase + static_cast<size_t>(r) * srcUvStride, uvW);
            }
        }
    } else {
        // Short buffer: zero-pad safely rather than over-reading caller memory.
        memset(yuvScratch_.data(), 0, yuvScratch_.size());
        size_t copyY = std::min(len, ySize);
        memcpy(dstY, data, copyY);
        if (len > ySize) {
            size_t rem = std::min(len - ySize, 2 * uvSize);
            memcpy(dstU, data + ySize, rem);
        }
    }

    ih264e_video_encode_ip_t ip{};
    ih264e_video_encode_op_t op{};
    auto* pe = &ip.s_ive_ip;
    auto* po = &op.s_ive_op;
    pe->u4_size = sizeof(ive_video_encode_ip_t);
    po->u4_size = sizeof(ive_video_encode_op_t);
    pe->e_cmd = IVE_CMD_VIDEO_ENCODE;
    pe->u4_is_last = 0;
    uint64_t ts = static_cast<uint64_t>(ptsUs);
    pe->u4_timestamp_high = static_cast<UWORD32>(ts >> 32);
    pe->u4_timestamp_low = static_cast<UWORD32>(ts & 0xFFFFFFFFULL);

    pe->s_inp_buf.u4_size = sizeof(iv_raw_buf_t);
    pe->s_inp_buf.e_color_fmt = IV_YUV_420P;
    pe->s_inp_buf.apv_bufs[0] = dstY;
    pe->s_inp_buf.apv_bufs[1] = dstU;
    pe->s_inp_buf.apv_bufs[2] = dstV;
    pe->s_inp_buf.au4_wd[0] = static_cast<UWORD32>(width_);
    pe->s_inp_buf.au4_wd[1] = static_cast<UWORD32>(width_ / 2);
    pe->s_inp_buf.au4_wd[2] = static_cast<UWORD32>(width_ / 2);
    pe->s_inp_buf.au4_ht[0] = static_cast<UWORD32>(height_);
    pe->s_inp_buf.au4_ht[1] = static_cast<UWORD32>(height_ / 2);
    pe->s_inp_buf.au4_ht[2] = static_cast<UWORD32>(height_ / 2);
    pe->s_inp_buf.au4_strd[0] = static_cast<UWORD32>(width_);
    pe->s_inp_buf.au4_strd[1] = static_cast<UWORD32>(width_ / 2);
    pe->s_inp_buf.au4_strd[2] = static_cast<UWORD32>(width_ / 2);

    pe->s_out_buf.pv_buf = outScratch_.data();
    pe->s_out_buf.u4_bufsize = static_cast<UWORD32>(outScratch_.size());

    IV_STATUS_T st = ih264e_api_function(ctx, &ip, &op);
    if (st != IV_SUCCESS) {
        MBLOGW(kEncTag, "encodeFrame failed: err=0x%x", po->u4_error_code);
        return false;
    }
    if (po->output_present && po->s_out_buf.u4_bytes > 0) {
        AvcEncodedPacket pkt;
        pkt.data.assign(outScratch_.data(), outScratch_.data() + po->s_out_buf.u4_bytes);
        uint64_t outTs = (static_cast<uint64_t>(po->u4_timestamp_high) << 32) | po->u4_timestamp_low;
        pkt.ptsUs = static_cast<int64_t>(outTs);
        pkt.isKeyFrame = (po->u4_encoded_frame_type == IV_IDR_FRAME ||
                          po->u4_encoded_frame_type == IV_I_FRAME);
        pkt.isCodecConfig = false;
        outPackets.push_back(std::move(pkt));
    }
    return true;
}

void AvcSoftEncoder::flushEos(std::vector<AvcEncodedPacket>& outPackets) {
    if (!initialized_ || !codecCtx_) return;
    auto* ctx = static_cast<iv_obj_t*>(codecCtx_);
    for (int iter = 0; iter < 16; ++iter) {
        ih264e_video_encode_ip_t ip{};
        ih264e_video_encode_op_t op{};
        auto* pe = &ip.s_ive_ip;
        auto* po = &op.s_ive_op;
        pe->u4_size = sizeof(ive_video_encode_ip_t);
        po->u4_size = sizeof(ive_video_encode_op_t);
        pe->e_cmd = IVE_CMD_VIDEO_ENCODE;
        pe->u4_is_last = 1;
        pe->s_inp_buf.u4_size = sizeof(iv_raw_buf_t);
        pe->s_inp_buf.e_color_fmt = IV_YUV_420P;
        pe->s_out_buf.pv_buf = outScratch_.data();
        pe->s_out_buf.u4_bufsize = static_cast<UWORD32>(outScratch_.size());
        IV_STATUS_T st = ih264e_api_function(ctx, &ip, &op);
        if (st != IV_SUCCESS) break;
        if (po->output_present && po->s_out_buf.u4_bytes > 0) {
            AvcEncodedPacket pkt;
            pkt.data.assign(outScratch_.data(), outScratch_.data() + po->s_out_buf.u4_bytes);
            uint64_t outTs = (static_cast<uint64_t>(po->u4_timestamp_high) << 32) | po->u4_timestamp_low;
            pkt.ptsUs = static_cast<int64_t>(outTs);
            pkt.isKeyFrame = (po->u4_encoded_frame_type == IV_IDR_FRAME ||
                              po->u4_encoded_frame_type == IV_I_FRAME);
            pkt.isCodecConfig = false;
            outPackets.push_back(std::move(pkt));
        }
        if (po->u4_is_last) break;
    }
}

}  // namespace oh_media
