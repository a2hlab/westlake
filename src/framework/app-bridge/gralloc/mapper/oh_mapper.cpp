// oh_mapper.cpp -- mapper.oh.so, the stable-C AIMapper (version 5) that AOSP 17
// libui loads through AServiceManager_openDeclaredPassthroughHal("mapper", "oh").
// Design: doc/design/core-service/gralloc_adapter_design.html chapters 4, 6, 7.
//
// Backend (design decision D1 = direct dmabuf): every buffer this mapper sees is
// a dmabuf fd in the shared handle encoding (common/oh_gralloc_format.h), so
// CPU access is plain mmap(MAP_SHARED) plus DMA_BUF_IOCTL_SYNC around each
// access.  That is exactly what OH's own in-process display-buffer path does
// for a dmabuf on this device (Mmap / Unmap / FlushCache / InvalidateCache),
// without loading any VDI.  This library depends on no OH library at all.
//
// Per-process state (one record per imported handle): the mapping, the lock
// state and the mutable metadata (dataspace, blend mode, HDR blobs).  Mutable
// metadata does not travel to other processes except the dataspace initial
// value encoded at allocation -- the same limitation OH's own metadata store has
// on this device (design 8).
#define LOG_TAG "OH_GrallocMapper"

#include <aidl/android/hardware/graphics/common/BlendMode.h>
#include <aidl/android/hardware/graphics/common/ChromaSiting.h>
#include <aidl/android/hardware/graphics/common/Compression.h>
#include <aidl/android/hardware/graphics/common/Dataspace.h>
#include <aidl/android/hardware/graphics/common/Interlaced.h>
#include <aidl/android/hardware/graphics/common/PlaneLayoutComponentType.h>
#include <android-base/unique_fd.h>
#include <android/hardware/graphics/mapper/IMapper.h>
#include <android/hardware/graphics/mapper/utils/IMapperMetadataTypes.h>
#include <android/hardware/graphics/mapper/utils/IMapperProvider.h>
#include <cutils/native_handle.h>
#include <linux/dma-buf.h>
#include <log/log.h>
#include <sync/sync.h>

#include <errno.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <unistd.h>

#include <array>
#include <cinttypes>
#include <cstring>
#include <functional>
#include <map>
#include <mutex>
#include <optional>
#include <vector>

#include "oh_gralloc_format.h"

// Per-call trace of import / lock / unlock / free.  Diagnostic switch
// (engineering rule 2): 0 = off.  Error lines are never gated.
#ifndef OH_GRALLOC_DIAG
#define OH_GRALLOC_DIAG 0
#endif
#if OH_GRALLOC_DIAG
#define GR_TRACE(...) ALOGI(__VA_ARGS__)
#else
#define GR_TRACE(...) ((void)0)
#endif

using namespace ::aidl::android::hardware::graphics::common;
using namespace ::android::hardware::graphics::mapper;
using ::android::base::unique_fd;

namespace {

constexpr const char* kStandardMetadataName = "android.hardware.graphics.common.StandardMetadataType";
constexpr const char* kCompressionName = "android.hardware.graphics.common.Compression";
constexpr const char* kInterlacedName = "android.hardware.graphics.common.Interlaced";
constexpr const char* kChromaSitingName = "android.hardware.graphics.common.ChromaSiting";
constexpr const char* kComponentTypeName = "android.hardware.graphics.common.PlaneLayoutComponentType";

constexpr uint64_t kCpuReadMask = static_cast<uint64_t>(BufferUsage::CPU_READ_MASK);
constexpr uint64_t kCpuWriteMask = static_cast<uint64_t>(BufferUsage::CPU_WRITE_MASK);

bool isStandard(AIMapper_MetadataType t) {
    return t.name != nullptr && strcmp(t.name, kStandardMetadataName) == 0;
}

ExtendableType ext(const char* name, int64_t value) {
    ExtendableType e;
    e.name = name;
    e.value = value;
    return e;
}

PlaneLayoutComponent component(PlaneLayoutComponentType type, int64_t offsetInBits, int64_t sizeInBits) {
    PlaneLayoutComponent c;
    c.type = ext(kComponentTypeName, static_cast<int64_t>(type));
    c.offsetInBits = offsetInBits;
    c.sizeInBits = sizeInBits;
    return c;
}

int64_t alignUp(int64_t v, int64_t a) { return (v + a - 1) / a * a; }

struct Record {
    oh_gralloc::BufferDesc desc;
    void* addr = nullptr;           // mmap'ed base, kept until freeBuffer
    size_t mappedSize = 0;
    uint64_t lockedCpuUsage = 0;    // 0 = not locked
    Dataspace dataspace = Dataspace::UNKNOWN;
    BlendMode blendMode = BlendMode::INVALID;
    std::optional<Smpte2086> smpte2086;
    std::optional<Cta861_3> cta861_3;
    std::optional<std::vector<uint8_t>> smpte2094_10;
    std::optional<std::vector<uint8_t>> smpte2094_40;
    std::optional<std::vector<uint8_t>> smpte2094_50;
};

// Plane layout from format + stride + allocation size (design 7.5): OH's
// GetImageLayout is NOT_SUPPORT on this device, so the layout is computed.  For
// YUV the luma height alignment of the OH allocator is not exposed; it is
// recovered from the allocation size, and an answer that is not unique is
// reported as a failure instead of guessed.
bool computePlaneLayouts(const oh_gralloc::BufferDesc& d, std::vector<PlaneLayout>* out) {
    out->clear();
    const int64_t w = d.width, h = d.height, s = d.strideBytes;
    auto rgb = [&](int64_t bpp, std::vector<PlaneLayoutComponent> comps) {
        PlaneLayout p;
        p.components = std::move(comps);
        p.offsetInBytes = 0;
        p.sampleIncrementInBits = bpp * 8;
        p.strideInBytes = s;
        p.widthInSamples = w;
        p.heightInSamples = h;
        p.totalSizeInBytes = s * h;
        p.horizontalSubsampling = 1;
        p.verticalSubsampling = 1;
        out->push_back(std::move(p));
        return true;
    };
    using T = PlaneLayoutComponentType;
    switch (d.ohFormat) {
        case oh_gralloc::kOhFmtRgba8888:
            return rgb(4, {component(T::R, 0, 8), component(T::G, 8, 8), component(T::B, 16, 8),
                           component(T::A, 24, 8)});
        case oh_gralloc::kOhFmtRgbx8888:
            return rgb(4, {component(T::R, 0, 8), component(T::G, 8, 8), component(T::B, 16, 8)});
        case oh_gralloc::kOhFmtRgb888:
            return rgb(3, {component(T::R, 0, 8), component(T::G, 8, 8), component(T::B, 16, 8)});
        case oh_gralloc::kOhFmtRgb565:
            return rgb(2, {component(T::R, 11, 5), component(T::G, 5, 6), component(T::B, 0, 5)});
        case oh_gralloc::kOhFmtBgra8888:
            return rgb(4, {component(T::B, 0, 8), component(T::G, 8, 8), component(T::R, 16, 8),
                           component(T::A, 24, 8)});
        case oh_gralloc::kOhFmtRgba16Float:
            return rgb(8, {component(T::R, 0, 16), component(T::G, 16, 16), component(T::B, 32, 16),
                           component(T::A, 48, 16)});
        case oh_gralloc::kOhFmtRgba1010102:
            return rgb(4, {component(T::R, 0, 10), component(T::G, 10, 10), component(T::B, 20, 10),
                           component(T::A, 30, 2)});
        case oh_gralloc::kOhFmtBlob:
            return rgb(1, {component(T::RAW, 0, 8)});
        default:
            break;
    }

    // ---- YUV --------------------------------------------------------------
    const bool planar = d.ohFormat == oh_gralloc::kOhFmtYcrcb420P;
    const bool p010 = d.ohFormat == oh_gralloc::kOhFmtYcbcrP010;
    if (d.ohFormat != oh_gralloc::kOhFmtYcbcr420Sp && d.ohFormat != oh_gralloc::kOhFmtYcrcb420Sp &&
        !planar && !p010) {
        ALOGE("PLANE_LAYOUTS: OH format %d is not one this adapter allocates", d.ohFormat);
        return false;
    }
    const int64_t chromaStride = planar ? alignUp(s / 2, 16) : s;
    auto totalFor = [&](int64_t lumaRows) {
        const int64_t chromaRows = (lumaRows + 1) / 2;
        return s * lumaRows + (planar ? 2 * chromaStride * chromaRows : s * chromaRows);
    };
    const int64_t page = 4096;
    const int64_t sizeRounded = alignUp(d.size, page);
    std::optional<int64_t> lumaRows;
    bool ambiguous = false;
    for (int64_t a : {int64_t(1), int64_t(2), int64_t(16), int64_t(32), int64_t(64)}) {
        const int64_t rows = alignUp(h, a);
        const int64_t t = totalFor(rows);
        if (t == d.size || alignUp(t, page) == sizeRounded) {
            if (lumaRows && *lumaRows != rows) ambiguous = true;
            if (!lumaRows) lumaRows = rows;
        }
    }
    if (!lumaRows || ambiguous) {
        ALOGE("PLANE_LAYOUTS: cannot recover the luma height alignment of OH format %d "
              "%" PRId64 "x%" PRId64 " stride %" PRId64 " size %d (%s)", d.ohFormat, w, h, s, d.size,
              lumaRows ? "ambiguous" : "no candidate matches");
        return false;
    }
    const int64_t bits = p010 ? 16 : 8;
    PlaneLayout y;
    y.components = {component(T::Y, p010 ? 6 : 0, p010 ? 10 : 8)};
    y.offsetInBytes = 0;
    y.sampleIncrementInBits = bits;
    y.strideInBytes = s;
    y.widthInSamples = w;
    y.heightInSamples = h;
    y.totalSizeInBytes = s * *lumaRows;
    y.horizontalSubsampling = 1;
    y.verticalSubsampling = 1;
    out->push_back(y);
    const int64_t chromaOffset = s * *lumaRows;
    const int64_t chromaRows = (*lumaRows + 1) / 2;
    if (!planar) {
        PlaneLayout c;
        const bool crFirst = d.ohFormat == oh_gralloc::kOhFmtYcrcb420Sp;
        const int64_t first = p010 ? 6 : 0, second = bits + (p010 ? 6 : 0), depth = p010 ? 10 : 8;
        c.components = {component(crFirst ? T::CR : T::CB, first, depth),
                        component(crFirst ? T::CB : T::CR, second, depth)};
        c.offsetInBytes = chromaOffset;
        c.sampleIncrementInBits = bits * 2;
        c.strideInBytes = s;
        c.widthInSamples = w / 2;
        c.heightInSamples = h / 2;
        c.totalSizeInBytes = s * chromaRows;
        c.horizontalSubsampling = 2;
        c.verticalSubsampling = 2;
        out->push_back(c);
        return true;
    }
    // YV12: Y, then V (Cr), then U (Cb).
    for (int i = 0; i < 2; ++i) {
        PlaneLayout c;
        c.components = {component(i == 0 ? T::CR : T::CB, 0, 8)};
        c.offsetInBytes = chromaOffset + i * chromaStride * chromaRows;
        c.sampleIncrementInBits = 8;
        c.strideInBytes = chromaStride;
        c.widthInSamples = w / 2;
        c.heightInSamples = h / 2;
        c.totalSizeInBytes = chromaStride * chromaRows;
        c.horizontalSubsampling = 2;
        c.verticalSubsampling = 2;
        out->push_back(c);
    }
    return true;
}

int dmabufSync(int fd, uint64_t flags) {
    struct dma_buf_sync sync = {flags};
    int ret;
    do {
        ret = ioctl(fd, DMA_BUF_IOCTL_SYNC, &sync);
    } while (ret < 0 && (errno == EINTR || errno == EAGAIN));
    return ret;
}

uint64_t syncFlagsFor(uint64_t cpuUsage) {
    uint64_t f = 0;
    if (cpuUsage & kCpuReadMask) f |= DMA_BUF_SYNC_READ;
    if (cpuUsage & kCpuWriteMask) f |= DMA_BUF_SYNC_WRITE;
    return f;
}

}  // namespace

class OhMapperV5 final : public vendor::mapper::IMapperV5Impl {
public:
    OhMapperV5() { ALOGI("mapper.oh: AIMapper V5 loaded (pid %d), backend = direct dmabuf", getpid()); }
    ~OhMapperV5() override = default;

    AIMapper_Error importBuffer(const native_handle_t* _Nonnull handle,
                                buffer_handle_t _Nullable* _Nonnull outBufferHandle) override {
        oh_gralloc::BufferDesc desc;
        if (handle == nullptr || !oh_gralloc::decodeHandle(handle, &desc)) {
            ALOGE("importBuffer: handle is not an OH gralloc handle (numFds %d numInts %d)",
                  handle ? handle->numFds : -1, handle ? handle->numInts : -1);
            return AIMAPPER_ERROR_BAD_BUFFER;
        }
        // The dmabuf must really be as large as the handle claims, or a lock
        // would map past its end.
        const off_t real = lseek(handle->data[0], 0, SEEK_END);
        if (real >= 0 && real < desc.size) {
            ALOGE("importBuffer: dmabuf is %lld bytes, handle claims %d", static_cast<long long>(real),
                  desc.size);
            return AIMAPPER_ERROR_BAD_BUFFER;
        }
        native_handle_t* clone = native_handle_clone(handle);
        if (clone == nullptr) {
            ALOGE("importBuffer: native_handle_clone failed: %s", strerror(errno));
            return AIMAPPER_ERROR_NO_RESOURCES;
        }
        Record rec;
        rec.desc = desc;
        rec.dataspace = static_cast<Dataspace>(desc.dataspace);
        {
            std::lock_guard<std::mutex> lock(mLock);
            mRecords.emplace(clone, std::move(rec));
        }
        GR_TRACE("importBuffer id 0x%" PRIx64 " '%s' %dx%d ohfmt %d -> %p", desc.bufferId,
                 desc.name.c_str(), desc.width, desc.height, desc.ohFormat, clone);
        *outBufferHandle = clone;
        return AIMAPPER_ERROR_NONE;
    }

    AIMapper_Error freeBuffer(buffer_handle_t _Nonnull buffer) override {
        Record rec;
        {
            std::lock_guard<std::mutex> lock(mLock);
            auto it = mRecords.find(buffer);
            if (it == mRecords.end()) {
                ALOGE("freeBuffer: %p was not imported by this mapper", buffer);
                return AIMAPPER_ERROR_BAD_BUFFER;
            }
            rec = std::move(it->second);
            mRecords.erase(it);
        }
        if (rec.addr != nullptr) munmap(rec.addr, rec.mappedSize);
        GR_TRACE("freeBuffer id 0x%" PRIx64 " %p", rec.desc.bufferId, buffer);
        native_handle_close(buffer);
        native_handle_delete(const_cast<native_handle_t*>(buffer));
        return AIMAPPER_ERROR_NONE;
    }

    AIMapper_Error getTransportSize(buffer_handle_t _Nonnull buffer, uint32_t* _Nonnull outNumFds,
                                    uint32_t* _Nonnull outNumInts) override {
        std::lock_guard<std::mutex> lock(mLock);
        if (mRecords.find(buffer) == mRecords.end()) return AIMAPPER_ERROR_BAD_BUFFER;
        // No process-local data is appended to the handle.
        *outNumFds = static_cast<uint32_t>(buffer->numFds);
        *outNumInts = static_cast<uint32_t>(buffer->numInts);
        return AIMAPPER_ERROR_NONE;
    }

    AIMapper_Error lock(buffer_handle_t _Nonnull buffer, uint64_t cpuUsage, ARect region,
                        int acquireFenceRaw, void* _Nullable* _Nonnull outData) override {
        unique_fd acquireFence(acquireFenceRaw);  // owned in every outcome
        std::lock_guard<std::mutex> lock(mLock);
        auto it = mRecords.find(buffer);
        if (it == mRecords.end()) {
            ALOGE("lock: %p was not imported by this mapper", buffer);
            return AIMAPPER_ERROR_BAD_BUFFER;
        }
        Record& r = it->second;
        const uint64_t want = cpuUsage & (kCpuReadMask | kCpuWriteMask);
        if (want == 0 || (cpuUsage & ~(kCpuReadMask | kCpuWriteMask)) != 0) {
            ALOGE("lock id 0x%" PRIx64 ": bad cpuUsage 0x%" PRIx64, r.desc.bufferId, cpuUsage);
            return AIMAPPER_ERROR_BAD_VALUE;
        }
        if (((want & kCpuReadMask) && !(r.desc.aospUsage & kCpuReadMask)) ||
            ((want & kCpuWriteMask) && !(r.desc.aospUsage & kCpuWriteMask))) {
            ALOGE("lock id 0x%" PRIx64 ": cpuUsage 0x%" PRIx64 " not allowed by buffer usage 0x%" PRIx64,
                  r.desc.bufferId, cpuUsage, r.desc.aospUsage);
            return AIMAPPER_ERROR_BAD_VALUE;
        }
        if (r.desc.aospUsage & static_cast<uint64_t>(BufferUsage::PROTECTED)) {
            ALOGE("lock id 0x%" PRIx64 ": protected buffer cannot be CPU-mapped", r.desc.bufferId);
            return AIMAPPER_ERROR_BAD_VALUE;
        }
        const bool whole = region.left == 0 && region.top == 0 && region.right == 0 && region.bottom == 0;
        if (!whole && (region.left < 0 || region.top < 0 || region.right <= region.left ||
                       region.bottom <= region.top || region.right > r.desc.width ||
                       region.bottom > r.desc.height)) {
            ALOGE("lock id 0x%" PRIx64 ": access region [%d,%d,%d,%d] outside %dx%d", r.desc.bufferId,
                  region.left, region.top, region.right, region.bottom, r.desc.width, r.desc.height);
            return AIMAPPER_ERROR_BAD_VALUE;
        }
        if (r.lockedCpuUsage != 0) {
            ALOGE("lock id 0x%" PRIx64 ": already locked", r.desc.bufferId);
            return AIMAPPER_ERROR_BAD_BUFFER;
        }
        if (acquireFence.ok() && sync_wait(acquireFence.get(), -1) != 0) {
            ALOGE("lock id 0x%" PRIx64 ": acquire fence wait failed: %s", r.desc.bufferId, strerror(errno));
            return AIMAPPER_ERROR_NO_RESOURCES;
        }
        const int fd = buffer->data[0];
        if (r.addr == nullptr) {
            const int prot = PROT_READ | ((r.desc.aospUsage & kCpuWriteMask) ? PROT_WRITE : 0);
            void* a = mmap(nullptr, static_cast<size_t>(r.desc.size), prot, MAP_SHARED, fd, 0);
            if (a == MAP_FAILED) {
                ALOGE("lock id 0x%" PRIx64 ": mmap(%d bytes) failed: %s", r.desc.bufferId, r.desc.size,
                      strerror(errno));
                return AIMAPPER_ERROR_NO_RESOURCES;
            }
            r.addr = a;
            r.mappedSize = static_cast<size_t>(r.desc.size);
        }
        if (dmabufSync(fd, DMA_BUF_SYNC_START | syncFlagsFor(want)) != 0) {
            ALOGE("lock id 0x%" PRIx64 ": DMA_BUF_IOCTL_SYNC start failed: %s", r.desc.bufferId,
                  strerror(errno));
            return AIMAPPER_ERROR_NO_RESOURCES;
        }
        r.lockedCpuUsage = want;
        GR_TRACE("lock id 0x%" PRIx64 " usage 0x%" PRIx64 " -> %p", r.desc.bufferId, want, r.addr);
        *outData = r.addr;
        return AIMAPPER_ERROR_NONE;
    }

    AIMapper_Error unlock(buffer_handle_t _Nonnull buffer, int* _Nonnull releaseFence) override {
        *releaseFence = -1;  // CPU access is complete when this returns
        std::lock_guard<std::mutex> lock(mLock);
        auto it = mRecords.find(buffer);
        if (it == mRecords.end() || it->second.lockedCpuUsage == 0) {
            ALOGE("unlock: %p is not locked", buffer);
            return AIMAPPER_ERROR_BAD_BUFFER;
        }
        Record& r = it->second;
        const int ret = dmabufSync(buffer->data[0], DMA_BUF_SYNC_END | syncFlagsFor(r.lockedCpuUsage));
        r.lockedCpuUsage = 0;
        if (ret != 0) {
            ALOGE("unlock id 0x%" PRIx64 ": DMA_BUF_IOCTL_SYNC end failed: %s", r.desc.bufferId,
                  strerror(errno));
            return AIMAPPER_ERROR_NO_RESOURCES;
        }
        GR_TRACE("unlock id 0x%" PRIx64, r.desc.bufferId);
        return AIMAPPER_ERROR_NONE;
    }

    // Flush: make CPU writes visible to devices while staying locked.
    AIMapper_Error flushLockedBuffer(buffer_handle_t _Nonnull buffer) override {
        return midLockSync(buffer, DMA_BUF_SYNC_WRITE, "flushLockedBuffer");
    }

    // Reread: make device writes visible to the CPU while staying locked.
    AIMapper_Error rereadLockedBuffer(buffer_handle_t _Nonnull buffer) override {
        return midLockSync(buffer, DMA_BUF_SYNC_READ, "rereadLockedBuffer");
    }

    int32_t getMetadata(buffer_handle_t _Nonnull buffer, AIMapper_MetadataType type,
                        void* _Nullable dest, size_t destSize) override {
        if (isStandard(type)) return getStandardMetadata(buffer, type.value, dest, destSize);
        return -AIMAPPER_ERROR_UNSUPPORTED;  // no vendor metadata types exist here
    }

    int32_t getStandardMetadata(buffer_handle_t _Nonnull buffer, int64_t standardType,
                                void* _Nullable dest, size_t destSize) override {
        std::lock_guard<std::mutex> lock(mLock);
        auto it = mRecords.find(buffer);
        if (it == mRecords.end()) return -AIMAPPER_ERROR_BAD_BUFFER;
        const Record& r = it->second;
        auto provider = [&]<StandardMetadataType T>(auto&& provide) -> int32_t {
            return getStandard(r, provide, StandardMetadata<T>{});
        };
        return provideStandardMetadata(static_cast<StandardMetadataType>(standardType), dest, destSize,
                                       provider);
    }

    AIMapper_Error setMetadata(buffer_handle_t _Nonnull buffer, AIMapper_MetadataType type,
                               const void* _Nonnull metadata, size_t size) override {
        if (isStandard(type)) return setStandardMetadata(buffer, type.value, metadata, size);
        return AIMAPPER_ERROR_UNSUPPORTED;
    }

    AIMapper_Error setStandardMetadata(buffer_handle_t _Nonnull buffer, int64_t rawType,
                                       const void* _Nonnull metadata, size_t size) override {
        const auto type = static_cast<StandardMetadataType>(rawType);
        switch (type) {
            case StandardMetadataType::DATASPACE:
            case StandardMetadataType::BLEND_MODE:
            case StandardMetadataType::SMPTE2086:
            case StandardMetadataType::CTA861_3:
            case StandardMetadataType::SMPTE2094_10:
            case StandardMetadataType::SMPTE2094_40:
            case StandardMetadataType::SMPTE2094_50:
                break;
            case StandardMetadataType::BUFFER_ID:
            case StandardMetadataType::NAME:
            case StandardMetadataType::WIDTH:
            case StandardMetadataType::HEIGHT:
            case StandardMetadataType::LAYER_COUNT:
            case StandardMetadataType::PIXEL_FORMAT_REQUESTED:
            case StandardMetadataType::USAGE:
                return AIMAPPER_ERROR_BAD_VALUE;  // immutable by contract
            default:
                return AIMAPPER_ERROR_UNSUPPORTED;
        }
        std::lock_guard<std::mutex> lock(mLock);
        auto it = mRecords.find(buffer);
        if (it == mRecords.end()) return AIMAPPER_ERROR_BAD_BUFFER;
        Record& r = it->second;
        auto applier = [&]<StandardMetadataType T>(auto&& value) -> AIMapper_Error {
            if constexpr (T == StandardMetadataType::DATASPACE) {
                r.dataspace = value;
            } else if constexpr (T == StandardMetadataType::BLEND_MODE) {
                r.blendMode = value;
            } else if constexpr (T == StandardMetadataType::SMPTE2086) {
                r.smpte2086 = std::move(value);
            } else if constexpr (T == StandardMetadataType::CTA861_3) {
                r.cta861_3 = std::move(value);
            } else if constexpr (T == StandardMetadataType::SMPTE2094_10) {
                r.smpte2094_10 = std::move(value);
            } else if constexpr (T == StandardMetadataType::SMPTE2094_40) {
                r.smpte2094_40 = std::move(value);
            } else if constexpr (T == StandardMetadataType::SMPTE2094_50) {
                r.smpte2094_50 = std::move(value);
            } else {
                return AIMAPPER_ERROR_UNSUPPORTED;
            }
            return AIMAPPER_ERROR_NONE;
        };
        return applyStandardMetadata(type, metadata, size, applier);
    }

    AIMapper_Error listSupportedMetadataTypes(
            const AIMapper_MetadataTypeDescription* _Nullable* _Nonnull outList,
            size_t* _Nonnull outCount) override {
        static constexpr auto d = [](StandardMetadataType t, bool settable) {
            return AIMapper_MetadataTypeDescription{
                    {kStandardMetadataName, static_cast<int64_t>(t)}, nullptr, true, settable, {0}};
        };
        static constexpr std::array<AIMapper_MetadataTypeDescription, 24> kTypes{
                d(StandardMetadataType::BUFFER_ID, false),
                d(StandardMetadataType::NAME, false),
                d(StandardMetadataType::WIDTH, false),
                d(StandardMetadataType::HEIGHT, false),
                d(StandardMetadataType::LAYER_COUNT, false),
                d(StandardMetadataType::PIXEL_FORMAT_REQUESTED, false),
                d(StandardMetadataType::PIXEL_FORMAT_FOURCC, false),
                d(StandardMetadataType::PIXEL_FORMAT_MODIFIER, false),
                d(StandardMetadataType::USAGE, false),
                d(StandardMetadataType::ALLOCATION_SIZE, false),
                d(StandardMetadataType::PROTECTED_CONTENT, false),
                d(StandardMetadataType::COMPRESSION, false),
                d(StandardMetadataType::INTERLACED, false),
                d(StandardMetadataType::CHROMA_SITING, false),
                d(StandardMetadataType::PLANE_LAYOUTS, false),
                d(StandardMetadataType::CROP, false),
                d(StandardMetadataType::DATASPACE, true),
                d(StandardMetadataType::BLEND_MODE, true),
                d(StandardMetadataType::SMPTE2086, true),
                d(StandardMetadataType::CTA861_3, true),
                d(StandardMetadataType::SMPTE2094_40, true),
                d(StandardMetadataType::SMPTE2094_10, true),
                d(StandardMetadataType::STRIDE, false),
                d(StandardMetadataType::SMPTE2094_50, true),
        };
        *outList = kTypes.data();
        *outCount = kTypes.size();
        return AIMAPPER_ERROR_NONE;
    }

    AIMapper_Error dumpBuffer(buffer_handle_t _Nonnull buffer, AIMapper_DumpBufferCallback _Nonnull cb,
                              void* _Null_unspecified context) override {
        std::lock_guard<std::mutex> lock(mLock);
        auto it = mRecords.find(buffer);
        if (it == mRecords.end()) return AIMAPPER_ERROR_BAD_BUFFER;
        dumpRecord(it->second, cb, context);
        return AIMAPPER_ERROR_NONE;
    }

    AIMapper_Error dumpAllBuffers(AIMapper_BeginDumpBufferCallback _Nonnull begin,
                                  AIMapper_DumpBufferCallback _Nonnull cb,
                                  void* _Null_unspecified context) override {
        std::lock_guard<std::mutex> lock(mLock);
        for (const auto& kv : mRecords) {
            begin(context);
            dumpRecord(kv.second, cb, context);
        }
        return AIMAPPER_ERROR_NONE;
    }

    AIMapper_Error getReservedRegion(buffer_handle_t _Nonnull buffer, void* _Nullable* _Nonnull outRegion,
                                     uint64_t* _Nonnull outSize) override {
        std::lock_guard<std::mutex> lock(mLock);
        if (mRecords.find(buffer) == mRecords.end()) return AIMAPPER_ERROR_BAD_BUFFER;
        // The allocator refuses reservedSize != 0, so no buffer has one.
        *outRegion = nullptr;
        *outSize = 0;
        return AIMAPPER_ERROR_NONE;
    }

private:
    AIMapper_Error midLockSync(buffer_handle_t buffer, uint64_t dir, const char* what) {
        std::lock_guard<std::mutex> lock(mLock);
        auto it = mRecords.find(buffer);
        if (it == mRecords.end() || it->second.lockedCpuUsage == 0) {
            ALOGE("%s: %p is not locked", what, buffer);
            return AIMAPPER_ERROR_BAD_BUFFER;
        }
        const int fd = buffer->data[0];
        if (dmabufSync(fd, DMA_BUF_SYNC_END | dir) != 0 || dmabufSync(fd, DMA_BUF_SYNC_START | dir) != 0) {
            ALOGE("%s id 0x%" PRIx64 ": DMA_BUF_IOCTL_SYNC failed: %s", what, it->second.desc.bufferId,
                  strerror(errno));
            return AIMAPPER_ERROR_NO_RESOURCES;
        }
        return AIMAPPER_ERROR_NONE;
    }

    template <typename F, StandardMetadataType T>
    int32_t getStandard(const Record& r, F&& provide, StandardMetadata<T>) {
        const auto& d = r.desc;
        const auto info = oh_gralloc::describeOhFormat(d.ohFormat);
        if constexpr (T == StandardMetadataType::BUFFER_ID) {
            return provide(d.bufferId);
        } else if constexpr (T == StandardMetadataType::NAME) {
            return provide(d.name);
        } else if constexpr (T == StandardMetadataType::WIDTH) {
            return provide(static_cast<uint64_t>(d.width));
        } else if constexpr (T == StandardMetadataType::HEIGHT) {
            return provide(static_cast<uint64_t>(d.height));
        } else if constexpr (T == StandardMetadataType::LAYER_COUNT) {
            return provide(static_cast<uint64_t>(1));
        } else if constexpr (T == StandardMetadataType::PIXEL_FORMAT_REQUESTED) {
            return provide(static_cast<PixelFormat>(d.aospFormat));
        } else if constexpr (T == StandardMetadataType::PIXEL_FORMAT_FOURCC) {
            return provide(oh_gralloc::drmFourccOf(d.ohFormat));
        } else if constexpr (T == StandardMetadataType::PIXEL_FORMAT_MODIFIER) {
            return provide(static_cast<uint64_t>(0));  // DRM_FORMAT_MOD_LINEAR
        } else if constexpr (T == StandardMetadataType::USAGE) {
            return provide(static_cast<BufferUsage>(d.aospUsage));
        } else if constexpr (T == StandardMetadataType::ALLOCATION_SIZE) {
            return provide(static_cast<uint64_t>(d.size));
        } else if constexpr (T == StandardMetadataType::PROTECTED_CONTENT) {
            return provide(static_cast<uint64_t>(
                    (d.aospUsage & static_cast<uint64_t>(BufferUsage::PROTECTED)) ? 1 : 0));
        } else if constexpr (T == StandardMetadataType::COMPRESSION) {
            return provide(ext(kCompressionName, static_cast<int64_t>(Compression::NONE)));
        } else if constexpr (T == StandardMetadataType::INTERLACED) {
            return provide(ext(kInterlacedName, static_cast<int64_t>(Interlaced::NONE)));
        } else if constexpr (T == StandardMetadataType::CHROMA_SITING) {
            const bool yuv = info && info->isYuv;
            return provide(ext(kChromaSitingName, static_cast<int64_t>(
                    yuv ? ChromaSiting::SITED_INTERSTITIAL : ChromaSiting::NONE)));
        } else if constexpr (T == StandardMetadataType::PLANE_LAYOUTS) {
            std::vector<PlaneLayout> layouts;
            if (!computePlaneLayouts(d, &layouts)) return -AIMAPPER_ERROR_NO_RESOURCES;
            return provide(layouts);
        } else if constexpr (T == StandardMetadataType::CROP) {
            std::vector<PlaneLayout> layouts;
            if (!computePlaneLayouts(d, &layouts)) return -AIMAPPER_ERROR_NO_RESOURCES;
            std::vector<Rect> crops(layouts.size());
            for (Rect& c : crops) {
                c.left = 0; c.top = 0; c.right = d.width; c.bottom = d.height;
            }
            return provide(crops);
        } else if constexpr (T == StandardMetadataType::DATASPACE) {
            return provide(r.dataspace);
        } else if constexpr (T == StandardMetadataType::BLEND_MODE) {
            return provide(r.blendMode);
        } else if constexpr (T == StandardMetadataType::SMPTE2086) {
            return r.smpte2086 ? provide(r.smpte2086) : 0;
        } else if constexpr (T == StandardMetadataType::CTA861_3) {
            return r.cta861_3 ? provide(r.cta861_3) : 0;
        } else if constexpr (T == StandardMetadataType::SMPTE2094_10) {
            return r.smpte2094_10 ? provide(r.smpte2094_10) : 0;
        } else if constexpr (T == StandardMetadataType::SMPTE2094_40) {
            return r.smpte2094_40 ? provide(r.smpte2094_40) : 0;
        } else if constexpr (T == StandardMetadataType::STRIDE) {
            return provide(static_cast<uint32_t>(d.stridePixels));
        } else if constexpr (T == StandardMetadataType::SMPTE2094_50) {
            return r.smpte2094_50 ? provide(r.smpte2094_50) : 0;
        } else {
            return -AIMAPPER_ERROR_UNSUPPORTED;
        }
    }

    void dumpRecord(const Record& r, AIMapper_DumpBufferCallback cb, void* context) {
        std::vector<uint8_t> buf(10240);
        AIMapper_MetadataType type{kStandardMetadataName, 0};
        auto dump = [&]<StandardMetadataType T>(StandardMetadata<T>) {
            auto inner = [&](const typename StandardMetadata<T>::value_type& value) -> int32_t {
                int32_t n = StandardMetadata<T>::value::encode(value, buf.data(), buf.size());
                if (n > static_cast<int32_t>(buf.size())) {
                    buf.resize(static_cast<size_t>(n));
                    n = StandardMetadata<T>::value::encode(value, buf.data(), buf.size());
                }
                if (n >= 0 && n <= static_cast<int32_t>(buf.size())) {
                    type.value = static_cast<int64_t>(T);
                    cb(context, type, buf.data(), static_cast<size_t>(n));
                }
                return n;
            };
            getStandard(r, inner, StandardMetadata<T>{});
        };
        dump(StandardMetadata<StandardMetadataType::BUFFER_ID>{});
        dump(StandardMetadata<StandardMetadataType::NAME>{});
        dump(StandardMetadata<StandardMetadataType::WIDTH>{});
        dump(StandardMetadata<StandardMetadataType::HEIGHT>{});
        dump(StandardMetadata<StandardMetadataType::LAYER_COUNT>{});
        dump(StandardMetadata<StandardMetadataType::PIXEL_FORMAT_REQUESTED>{});
        dump(StandardMetadata<StandardMetadataType::PIXEL_FORMAT_FOURCC>{});
        dump(StandardMetadata<StandardMetadataType::USAGE>{});
        dump(StandardMetadata<StandardMetadataType::ALLOCATION_SIZE>{});
        dump(StandardMetadata<StandardMetadataType::STRIDE>{});
        dump(StandardMetadata<StandardMetadataType::PLANE_LAYOUTS>{});
        dump(StandardMetadata<StandardMetadataType::DATASPACE>{});
        dump(StandardMetadata<StandardMetadataType::BLEND_MODE>{});
    }

    std::mutex mLock;
    std::map<buffer_handle_t, Record> mRecords;
};

extern "C" __attribute__((visibility("default"))) uint32_t ANDROID_HAL_MAPPER_VERSION = AIMAPPER_VERSION_5;

extern "C" __attribute__((visibility("default"))) AIMapper_Error AIMapper_loadIMapper(
        AIMapper* _Nullable* _Nonnull outImplementation) {
    static vendor::mapper::IMapperProvider<OhMapperV5> provider;
    return provider.load(outImplementation);
}
