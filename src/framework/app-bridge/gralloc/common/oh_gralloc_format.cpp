// oh_gralloc_format.cpp -- see oh_gralloc_format.h.
#include "oh_gralloc_format.h"

#include <unistd.h>

#include <atomic>
#include <cstring>

namespace oh_gralloc {

namespace {

constexpr uint64_t u(BufferUsage b) { return static_cast<uint64_t>(b); }

constexpr uint32_t fourcc(char a, char b, char c, char d) {
    return static_cast<uint32_t>(a) | (static_cast<uint32_t>(b) << 8) |
           (static_cast<uint32_t>(c) << 16) | (static_cast<uint32_t>(d) << 24);
}

// libui's Gralloc5 makeDescriptor lets bits 10 and 13 through although they
// name nothing in BufferUsage (legacy GRALLOC_USAGE_HW_2D / EXTERNAL_DISP);
// they carry no requirement an allocator could honour, so they are accepted
// and not translated, exactly as AOSP's own validation treats them.
constexpr uint64_t kLegacyPassBits = (1ULL << 10) | (1ULL << 13);

constexpr uint64_t kVideoCameraUsage =
        u(BufferUsage::VIDEO_ENCODER) | u(BufferUsage::VIDEO_DECODER) |
        u(BufferUsage::CAMERA_OUTPUT) | u(BufferUsage::CAMERA_INPUT);

}  // namespace

std::optional<FormatInfo> describeOhFormat(int32_t ohFormat) {
    switch (ohFormat) {
        case kOhFmtRgba8888:    return FormatInfo{kOhFmtRgba8888, 4, false};
        case kOhFmtRgbx8888:    return FormatInfo{kOhFmtRgbx8888, 4, false};
        case kOhFmtRgb888:      return FormatInfo{kOhFmtRgb888, 3, false};
        case kOhFmtRgb565:      return FormatInfo{kOhFmtRgb565, 2, false};
        case kOhFmtBgra8888:    return FormatInfo{kOhFmtBgra8888, 4, false};
        case kOhFmtRgba16Float: return FormatInfo{kOhFmtRgba16Float, 8, false};
        case kOhFmtRgba1010102: return FormatInfo{kOhFmtRgba1010102, 4, false};
        case kOhFmtYcbcr420Sp:  return FormatInfo{kOhFmtYcbcr420Sp, 1, true};
        case kOhFmtYcrcb420Sp:  return FormatInfo{kOhFmtYcrcb420Sp, 1, true};
        case kOhFmtYcrcb420P:   return FormatInfo{kOhFmtYcrcb420P, 1, true};
        case kOhFmtYcbcrP010:   return FormatInfo{kOhFmtYcbcrP010, 2, true};
        case kOhFmtBlob:        return FormatInfo{kOhFmtBlob, 1, false};
        default:                return std::nullopt;
    }
}

std::optional<FormatInfo> resolveFormat(PixelFormat requested, uint64_t aospUsage) {
    switch (requested) {
        case PixelFormat::RGBA_8888:    return describeOhFormat(kOhFmtRgba8888);
        case PixelFormat::RGBX_8888:    return describeOhFormat(kOhFmtRgbx8888);
        case PixelFormat::RGB_888:      return describeOhFormat(kOhFmtRgb888);
        case PixelFormat::RGB_565:      return describeOhFormat(kOhFmtRgb565);
        case PixelFormat::BGRA_8888:    return describeOhFormat(kOhFmtBgra8888);
        case PixelFormat::RGBA_FP16:    return describeOhFormat(kOhFmtRgba16Float);
        case PixelFormat::RGBA_1010102: return describeOhFormat(kOhFmtRgba1010102);
        case PixelFormat::YCRCB_420_SP: return describeOhFormat(kOhFmtYcrcb420Sp);
        case PixelFormat::YV12:         return describeOhFormat(kOhFmtYcrcb420P);
        case PixelFormat::YCBCR_P010:   return describeOhFormat(kOhFmtYcbcrP010);
        case PixelFormat::BLOB:         return describeOhFormat(kOhFmtBlob);
        // Flexible YUV: described to the caller through PLANE_LAYOUTS.
        case PixelFormat::YCBCR_420_888: return describeOhFormat(kOhFmtYcbcr420Sp);
        // Design decision D3: video / camera producers get NV12, everything
        // else RGBA_8888.  The requested value is kept in the handle, and
        // libui's validateBufferSize skips the format check for this case.
        case PixelFormat::IMPLEMENTATION_DEFINED:
            return describeOhFormat((aospUsage & kVideoCameraUsage) ? kOhFmtYcbcr420Sp
                                                                     : kOhFmtRgba8888);
        default:
            return std::nullopt;
    }
}

uint32_t drmFourccOf(int32_t ohFormat) {
    switch (ohFormat) {
        case kOhFmtRgba8888:    return fourcc('A', 'B', '2', '4');  // DRM_FORMAT_ABGR8888
        case kOhFmtRgbx8888:    return fourcc('X', 'B', '2', '4');  // DRM_FORMAT_XBGR8888
        case kOhFmtRgb888:      return fourcc('B', 'G', '2', '4');  // DRM_FORMAT_BGR888
        case kOhFmtRgb565:      return fourcc('R', 'G', '1', '6');  // DRM_FORMAT_RGB565
        case kOhFmtBgra8888:    return fourcc('A', 'R', '2', '4');  // DRM_FORMAT_ARGB8888
        case kOhFmtRgba16Float: return fourcc('A', 'B', '4', 'H');  // DRM_FORMAT_ABGR16161616F
        case kOhFmtRgba1010102: return fourcc('A', 'B', '3', '0');  // DRM_FORMAT_ABGR2101010
        case kOhFmtYcbcr420Sp:  return fourcc('N', 'V', '1', '2');
        case kOhFmtYcrcb420Sp:  return fourcc('N', 'V', '2', '1');
        case kOhFmtYcrcb420P:   return fourcc('Y', 'V', '1', '2');  // DRM_FORMAT_YVU420
        case kOhFmtYcbcrP010:   return fourcc('P', '0', '1', '0');
        case kOhFmtBlob:        return fourcc('R', '8', ' ', ' ');  // DRM_FORMAT_R8
        default:                return 0;
    }
}

uint64_t supportedAospUsageMask() {
    return u(BufferUsage::CPU_READ_MASK) | u(BufferUsage::CPU_WRITE_MASK) |
           u(BufferUsage::GPU_TEXTURE) | u(BufferUsage::GPU_RENDER_TARGET) |
           u(BufferUsage::COMPOSER_OVERLAY) | u(BufferUsage::PROTECTED) |
           u(BufferUsage::VIDEO_ENCODER) | u(BufferUsage::VIDEO_DECODER) |
           u(BufferUsage::CAMERA_OUTPUT) | u(BufferUsage::CAMERA_INPUT) | kLegacyPassBits;
}

std::optional<uint64_t> mapUsage(uint64_t a) {
    if (a & ~supportedAospUsageMask()) return std::nullopt;
    uint64_t oh = kOhUsageMemDma;
    const uint64_t cpuRead = a & u(BufferUsage::CPU_READ_MASK);
    const uint64_t cpuWrite = a & u(BufferUsage::CPU_WRITE_MASK);
    if (cpuRead != 0) {
        oh |= kOhUsageCpuRead;
        if (cpuRead == u(BufferUsage::CPU_READ_OFTEN)) oh |= kOhUsageCpuReadOften;
    }
    if (cpuWrite != 0) oh |= kOhUsageCpuWrite;
    if (a & u(BufferUsage::GPU_TEXTURE)) oh |= kOhUsageHwTexture;
    if (a & u(BufferUsage::GPU_RENDER_TARGET)) oh |= kOhUsageHwRender;
    if (a & u(BufferUsage::COMPOSER_OVERLAY)) oh |= kOhUsageHwComposer;
    if (a & u(BufferUsage::PROTECTED)) oh |= kOhUsageProtected;
    if (a & u(BufferUsage::VIDEO_ENCODER)) oh |= kOhUsageVideoEncoder;
    if (a & u(BufferUsage::VIDEO_DECODER)) oh |= kOhUsageVideoDecoder;
    if (a & u(BufferUsage::CAMERA_OUTPUT)) oh |= kOhUsageCameraWrite;
    if (a & u(BufferUsage::CAMERA_INPUT)) oh |= kOhUsageCameraRead;
    return oh;
}

std::vector<int32_t> encodeInts(const BufferDesc& d, const int32_t* ohReserveInts,
                                int numOhReserveInts) {
    if (numOhReserveInts < 0) numOhReserveInts = 0;
    std::vector<int32_t> v(kHeaderInts + static_cast<size_t>(numOhReserveInts), 0);
    int32_t* ints = v.data();
    ints[kIntMagic] = kHandleMagic;
    ints[kIntVersion] = kHandleVersion;
    ints[kIntWidth] = d.width;
    ints[kIntHeight] = d.height;
    ints[kIntStridePixels] = d.stridePixels;
    ints[kIntStrideBytes] = d.strideBytes;
    ints[kIntSize] = d.size;
    ints[kIntOhFormat] = d.ohFormat;
    ints[kIntAospFormat] = d.aospFormat;
    ints[kIntAospUsageLo] = static_cast<int32_t>(d.aospUsage & 0xFFFFFFFFu);
    ints[kIntAospUsageHi] = static_cast<int32_t>(d.aospUsage >> 32);
    ints[kIntOhUsageLo] = static_cast<int32_t>(d.ohUsage & 0xFFFFFFFFu);
    ints[kIntOhUsageHi] = static_cast<int32_t>(d.ohUsage >> 32);
    ints[kIntBufferIdLo] = static_cast<int32_t>(d.bufferId & 0xFFFFFFFFu);
    ints[kIntBufferIdHi] = static_cast<int32_t>(d.bufferId >> 32);
    ints[kIntDataspace] = d.dataspace;
    ints[kIntOhReserveInts] = numOhReserveInts;
    const size_t nameLen = d.name.size() < kNameMaxBytes ? d.name.size() : kNameMaxBytes;
    ints[kIntNameLen] = static_cast<int32_t>(nameLen);
    std::memset(&ints[kIntNameStart], 0, kNameInts * sizeof(int32_t));
    std::memcpy(&ints[kIntNameStart], d.name.data(), nameLen);
    for (int i = 0; i < numOhReserveInts; ++i) ints[kHeaderInts + i] = ohReserveInts[i];
    return v;
}

bool decodeHandle(const native_handle_t* h, BufferDesc* out) {
    if (h == nullptr || h->numFds < 1 || h->numInts < static_cast<int>(kHeaderInts)) return false;
    const int32_t* ints = &h->data[h->numFds];
    if (ints[kIntMagic] != kHandleMagic || ints[kIntVersion] != kHandleVersion) return false;
    if (ints[kIntOhReserveInts] < 0 ||
        h->numInts != static_cast<int>(kHeaderInts) + ints[kIntOhReserveInts]) {
        return false;
    }
    const int32_t nameLen = ints[kIntNameLen];
    if (nameLen < 0 || nameLen > static_cast<int32_t>(kNameMaxBytes)) return false;
    out->width = ints[kIntWidth];
    out->height = ints[kIntHeight];
    out->stridePixels = ints[kIntStridePixels];
    out->strideBytes = ints[kIntStrideBytes];
    out->size = ints[kIntSize];
    out->ohFormat = ints[kIntOhFormat];
    out->aospFormat = ints[kIntAospFormat];
    out->aospUsage = static_cast<uint32_t>(ints[kIntAospUsageLo]) |
                     (static_cast<uint64_t>(static_cast<uint32_t>(ints[kIntAospUsageHi])) << 32);
    out->ohUsage = static_cast<uint32_t>(ints[kIntOhUsageLo]) |
                   (static_cast<uint64_t>(static_cast<uint32_t>(ints[kIntOhUsageHi])) << 32);
    out->bufferId = static_cast<uint32_t>(ints[kIntBufferIdLo]) |
                    (static_cast<uint64_t>(static_cast<uint32_t>(ints[kIntBufferIdHi])) << 32);
    out->dataspace = ints[kIntDataspace];
    out->name.assign(reinterpret_cast<const char*>(&ints[kIntNameStart]), static_cast<size_t>(nameLen));
    return out->width > 0 && out->height > 0 && out->size > 0;
}

uint64_t nextBufferId() {
    static std::atomic<uint64_t> counter{0};
    const uint64_t pidPart = (static_cast<uint64_t>(getpid()) & 0xFFFFu) << 48;
    return pidPart | (1ULL << 47) | (++counter & ((1ULL << 47) - 1));
}

}  // namespace oh_gralloc
