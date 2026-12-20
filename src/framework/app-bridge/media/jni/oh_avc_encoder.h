/*
 * oh_avc_encoder.h — In-process H.264 (video/avc) software encoder backed by
 * AOSP's Apache-2.0 Ittiam libavcenc (external/libavc, the same encoder core
 * used by Android's c2.android.avc.encoder).
 *
 * Produces standards-compliant Annex-B H.264 streams (SPS/PPS codec config,
 * IDR keyframes, P-frames, clean EOS flush) without relying on absent OH BSP
 * encoder plugins.
 */
#pragma once

#include <cstddef>
#include <cstdint>
#include <vector>

namespace oh_media {

struct AvcEncodedPacket {
    std::vector<uint8_t> data;
    int64_t ptsUs = 0;
    bool isKeyFrame = false;
    bool isCodecConfig = false;
};

class AvcSoftEncoder {
public:
    AvcSoftEncoder();
    ~AvcSoftEncoder();

    AvcSoftEncoder(const AvcSoftEncoder&) = delete;
    AvcSoftEncoder& operator=(const AvcSoftEncoder&) = delete;

    bool init(int width, int height, int bitrate, int fps, int iFrameIntervalSec,
              int colorFormat, int stride, int sliceHeight);
    void release();

    bool isInitialized() const { return initialized_; }
    int width() const { return width_; }
    int height() const { return height_; }
    int stride() const { return stride_; }
    int sliceHeight() const { return sliceHeight_; }

    const std::vector<uint8_t>& headerAnnexB() const { return headerAnnexB_; }
    const std::vector<uint8_t>& csd0() const { return csd0_; }  // SPS (with 00 00 00 01)
    const std::vector<uint8_t>& csd1() const { return csd1_; }  // PPS (with 00 00 00 01)

    void requestSyncFrame();
    void setBitrate(int bitrate);

    bool encodeFrame(const uint8_t* data, size_t len, int64_t ptsUs,
                     std::vector<AvcEncodedPacket>& outPackets);
    void flushEos(std::vector<AvcEncodedPacket>& outPackets);

private:
    void* codecCtx_ = nullptr;
    void* memRecords_ = nullptr;
    size_t numMemRecords_ = 0;
    bool initialized_ = false;

    int width_ = 320;
    int height_ = 240;
    int stride_ = 320;
    int sliceHeight_ = 240;
    int bitrate_ = 500000;
    int fps_ = 30;
    int gop_ = 30;
    int colorFormat_ = 0x7f420888;
    bool syncRequested_ = false;

    std::vector<uint8_t> yuvScratch_;
    std::vector<uint8_t> outScratch_;
    std::vector<uint8_t> headerAnnexB_;
    std::vector<uint8_t> csd0_;
    std::vector<uint8_t> csd1_;

    bool extractHeader();
    void splitSpsPps(const uint8_t* data, size_t len);
};

}  // namespace oh_media
