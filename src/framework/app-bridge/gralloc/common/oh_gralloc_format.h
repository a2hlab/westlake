// oh_gralloc_format.h -- the rules both halves of the Gralloc5 adapter share:
// the in-process IAllocator (liboh_adapter_bridge.so, GRALLOC module) and the
// stable-C mapper (mapper.oh.so).  Design: doc/design/core-service/
// gralloc_adapter_design.html chapter 7.
//
// Both sides compile this very file, so a buffer is described by one set of
// rules no matter which side looks at it.  AOSP values come from the vendored
// AIDL enums (gen-aidl/); OH values are named constants here because the
// mapper must not depend on any OH header -- the allocator TU static_asserts
// every one of them against OH's surface_type.h, so a drift fails the build.
//
// Rule: anything this file cannot map is REFUSED (std::nullopt / false), never
// folded into a default.  A silent default here is exactly the 2026-05-01
// pixel-format failure mode (RGBA read as YUV by the consumer).
#pragma once

#include <aidl/android/hardware/graphics/common/BufferUsage.h>
#include <aidl/android/hardware/graphics/common/PixelFormat.h>
#include <cutils/native_handle.h>

#include <cstddef>
#include <cstdint>
#include <optional>
#include <string>
#include <vector>

namespace oh_gralloc {

using ::aidl::android::hardware::graphics::common::BufferUsage;
using ::aidl::android::hardware::graphics::common::PixelFormat;

// ---------------------------------------------------------------------------
// OH GraphicPixelFormat values (surface_type.h).  Checked by static_assert in
// oh_allocator_service.cpp.
// ---------------------------------------------------------------------------
constexpr int32_t kOhFmtRgb565 = 3;
constexpr int32_t kOhFmtRgbx8888 = 11;
constexpr int32_t kOhFmtRgba8888 = 12;
constexpr int32_t kOhFmtRgb888 = 13;
constexpr int32_t kOhFmtBgra8888 = 20;
constexpr int32_t kOhFmtYcbcr420Sp = 24;   // NV12
constexpr int32_t kOhFmtYcrcb420Sp = 25;   // NV21
constexpr int32_t kOhFmtYcrcb420P = 29;    // YV12 plane order Y, V, U
constexpr int32_t kOhFmtRgba1010102 = 34;
constexpr int32_t kOhFmtYcbcrP010 = 35;
constexpr int32_t kOhFmtBlob = 38;
constexpr int32_t kOhFmtRgba16Float = 39;

// ---------------------------------------------------------------------------
// OH BUFFER_USAGE_* bits (surface_type.h).  Checked likewise.
// ---------------------------------------------------------------------------
constexpr uint64_t kOhUsageCpuRead = 1ULL << 0;
constexpr uint64_t kOhUsageCpuWrite = 1ULL << 1;
constexpr uint64_t kOhUsageMemDma = 1ULL << 3;
constexpr uint64_t kOhUsageHwRender = 1ULL << 8;
constexpr uint64_t kOhUsageHwTexture = 1ULL << 9;
constexpr uint64_t kOhUsageHwComposer = 1ULL << 10;
constexpr uint64_t kOhUsageProtected = 1ULL << 11;
constexpr uint64_t kOhUsageCameraRead = 1ULL << 12;
constexpr uint64_t kOhUsageCameraWrite = 1ULL << 13;
constexpr uint64_t kOhUsageVideoEncoder = 1ULL << 14;
constexpr uint64_t kOhUsageVideoDecoder = 1ULL << 15;
constexpr uint64_t kOhUsageCpuReadOften = 1ULL << 16;

// ---------------------------------------------------------------------------
// Format resolution (design 7.2).
// ---------------------------------------------------------------------------
struct FormatInfo {
    int32_t ohFormat;
    // Bytes per pixel of the first plane; OH reports stride in bytes, AOSP's
    // STRIDE is in pixels, the two are converted with this.
    uint32_t bytesPerPixel;
    bool isYuv;
};

// Resolves the AOSP request (format + usage) to the OH format that is
// actually allocated.  IMPLEMENTATION_DEFINED and YCBCR_420_888 are flexible
// formats: the concrete choice depends on usage (design decision D3).
std::optional<FormatInfo> resolveFormat(PixelFormat requested, uint64_t aospUsage);

// Describes an already-allocated OH format (mapper side, PLANE_LAYOUTS /
// FOURCC).  nullopt for formats this adapter never allocates.
std::optional<FormatInfo> describeOhFormat(int32_t ohFormat);

// DRM fourcc of an OH format (PIXEL_FORMAT_FOURCC); 0 when unknown.
uint32_t drmFourccOf(int32_t ohFormat);

// ---------------------------------------------------------------------------
// Usage mapping (design 7.3).
// ---------------------------------------------------------------------------
// AOSP usage bits this adapter can honour.  Any bit outside this mask makes the
// request unsupported -- dropping it silently would hand the caller a buffer
// that lacks a property it asked for.
uint64_t supportedAospUsageMask();

// nullopt when aospUsage carries a bit outside supportedAospUsageMask().
// Every mapped allocation additionally carries MEM_DMA (dmabuf backing is what
// lets the fd travel between processes).
std::optional<uint64_t> mapUsage(uint64_t aospUsage);

// ---------------------------------------------------------------------------
// Handle encoding (design 7.1).  numFds = 1 + ohReserveFds.
// ---------------------------------------------------------------------------
constexpr int32_t kHandleMagic = 0x4F484742;  // 'OHGB'
constexpr int32_t kHandleVersion = 1;
constexpr size_t kNameMaxBytes = 127;         // BufferDescriptorInfo.name[128], NUL excluded
constexpr size_t kNameInts = 32;              // 128 bytes, fixed so the layout never shifts

enum HandleInt : size_t {
    kIntMagic = 0,
    kIntVersion,
    kIntWidth,
    kIntHeight,
    kIntStridePixels,
    kIntStrideBytes,
    kIntSize,
    kIntOhFormat,
    kIntAospFormat,
    kIntAospUsageLo,
    kIntAospUsageHi,
    kIntOhUsageLo,
    kIntOhUsageHi,
    kIntBufferIdLo,
    kIntBufferIdHi,
    kIntDataspace,
    kIntOhReserveInts,
    kIntNameLen,
    kIntNameStart,                              // kNameInts ints follow
    kHeaderInts = kIntNameStart + kNameInts,    // OH reserve ints follow
};

struct BufferDesc {
    int32_t width = 0;
    int32_t height = 0;
    int32_t stridePixels = 0;
    int32_t strideBytes = 0;
    int32_t size = 0;
    int32_t ohFormat = 0;
    int32_t aospFormat = 0;  // PIXEL_FORMAT_REQUESTED, as requested
    uint64_t aospUsage = 0;
    uint64_t ohUsage = 0;
    uint64_t bufferId = 0;
    int32_t dataspace = 0;
    std::string name;
};

// The int part of the handle (the fds travel separately: fds[0] = dmabuf, then
// the OH reserve fds).  Returned as a plain vector so the allocator side can
// fill an AIDL NativeHandle directly and needs no libcutils native_handle_*
// call (its DT_NEEDED set stays as approved).
std::vector<int32_t> encodeInts(const BufferDesc& desc, const int32_t* ohReserveInts,
                                int numOhReserveInts);

// Parses a handle whose ints come from encodeInts.  false when the magic,
// version or counts do not match -- the handle is not ours and must be refused.
// Reads only the struct fields: no libcutils call.
bool decodeHandle(const native_handle_t* handle, BufferDesc* out);

// Buffer id for a buffer allocated by this process: (pid & 0xFFFF) << 48, bit 47
// set (keeps it apart from OH SurfaceBufferImpl ids, which use the same pid
// prefix with a plain counter), then a per-process counter.
uint64_t nextBufferId();

}  // namespace oh_gralloc
