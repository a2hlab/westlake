// OhAllocatorService -- see the header for the contract.
#include "oh_allocator_service.h"

#include <aidl/android/hardware/graphics/allocator/AllocationError.h>
#include <android/binder_ibinder.h>
#include <android/binder_libbinder.h>
#include <android/binder_status.h>
#include <cutils/native_handle.h>

#include <fcntl.h>
#include <unistd.h>

#include <cstring>
#include <vector>

#include "oh_gralloc_format.h"

// OH surface client (liboh_kit_surface): SurfaceBuffer::Create / Alloc and the
// authoritative format / usage constants checked below.
#include "surface_buffer.h"
#include "surface_type.h"

// The NDK binder headers above pull in Bionic <syslog.h>, whose LOG_DEBUG /
// LOG_INFO macros would rewrite the identically named hilog LogLevel
// enumerators (same remedy as media_resource_manager_adapter.cpp).
#undef LOG_DEBUG
#undef LOG_INFO
#include "hilog/log.h"
#undef LOG_DOMAIN
#undef LOG_TAG
#define LOG_DOMAIN OH_ADAPTER_DOMAIN_NATIVE
#define LOG_TAG "OH_GrallocAlloc"
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)

// Per-call trace of the allocation path (descriptor, OH config, OH result).
// Diagnostic switch (engineering rule 2): 0 = off.  The one summary line per
// allocation and every error line are not gated.
#ifndef OH_GRALLOC_DIAG
#define OH_GRALLOC_DIAG 0
#endif

namespace adapter {
namespace gralloc {

using ::aidl::android::hardware::common::NativeHandle;
using ::aidl::android::hardware::graphics::allocator::AllocationError;
using ::aidl::android::hardware::graphics::common::PixelFormat;
using ::ndk::ScopedAStatus;

// The shared table names OH constants itself (the mapper may not include OH
// headers); prove every one of them against OH's own definition here.
static_assert(oh_gralloc::kOhFmtRgb565 == OHOS::GRAPHIC_PIXEL_FMT_RGB_565, "OH format drift");
static_assert(oh_gralloc::kOhFmtRgbx8888 == OHOS::GRAPHIC_PIXEL_FMT_RGBX_8888, "OH format drift");
static_assert(oh_gralloc::kOhFmtRgba8888 == OHOS::GRAPHIC_PIXEL_FMT_RGBA_8888, "OH format drift");
static_assert(oh_gralloc::kOhFmtRgb888 == OHOS::GRAPHIC_PIXEL_FMT_RGB_888, "OH format drift");
static_assert(oh_gralloc::kOhFmtBgra8888 == OHOS::GRAPHIC_PIXEL_FMT_BGRA_8888, "OH format drift");
static_assert(oh_gralloc::kOhFmtYcbcr420Sp == OHOS::GRAPHIC_PIXEL_FMT_YCBCR_420_SP, "OH format drift");
static_assert(oh_gralloc::kOhFmtYcrcb420Sp == OHOS::GRAPHIC_PIXEL_FMT_YCRCB_420_SP, "OH format drift");
static_assert(oh_gralloc::kOhFmtYcrcb420P == OHOS::GRAPHIC_PIXEL_FMT_YCRCB_420_P, "OH format drift");
static_assert(oh_gralloc::kOhFmtRgba1010102 == OHOS::GRAPHIC_PIXEL_FMT_RGBA_1010102, "OH format drift");
static_assert(oh_gralloc::kOhFmtYcbcrP010 == OHOS::GRAPHIC_PIXEL_FMT_YCBCR_P010, "OH format drift");
static_assert(oh_gralloc::kOhFmtBlob == OHOS::GRAPHIC_PIXEL_FMT_BLOB, "OH format drift");
static_assert(oh_gralloc::kOhFmtRgba16Float == OHOS::GRAPHIC_PIXEL_FMT_RGBA16_FLOAT, "OH format drift");
static_assert(oh_gralloc::kOhUsageCpuRead == OHOS::BUFFER_USAGE_CPU_READ, "OH usage drift");
static_assert(oh_gralloc::kOhUsageCpuWrite == OHOS::BUFFER_USAGE_CPU_WRITE, "OH usage drift");
static_assert(oh_gralloc::kOhUsageMemDma == OHOS::BUFFER_USAGE_MEM_DMA, "OH usage drift");
static_assert(oh_gralloc::kOhUsageHwRender == OHOS::BUFFER_USAGE_HW_RENDER, "OH usage drift");
static_assert(oh_gralloc::kOhUsageHwTexture == OHOS::BUFFER_USAGE_HW_TEXTURE, "OH usage drift");
static_assert(oh_gralloc::kOhUsageHwComposer == OHOS::BUFFER_USAGE_HW_COMPOSER, "OH usage drift");
static_assert(oh_gralloc::kOhUsageProtected == OHOS::BUFFER_USAGE_PROTECTED, "OH usage drift");
static_assert(oh_gralloc::kOhUsageCameraRead == OHOS::BUFFER_USAGE_CAMERA_READ, "OH usage drift");
static_assert(oh_gralloc::kOhUsageCameraWrite == OHOS::BUFFER_USAGE_CAMERA_WRITE, "OH usage drift");
static_assert(oh_gralloc::kOhUsageVideoEncoder == OHOS::BUFFER_USAGE_VIDEO_ENCODER, "OH usage drift");
static_assert(oh_gralloc::kOhUsageVideoDecoder == OHOS::BUFFER_USAGE_VIDEO_DECODER, "OH usage drift");
static_assert(oh_gralloc::kOhUsageCpuReadOften == OHOS::BUFFER_USAGE_CPU_READ_OFTEN, "OH usage drift");

namespace {

ScopedAStatus allocError(AllocationError e) {
    return ScopedAStatus::fromServiceSpecificError(static_cast<int32_t>(e));
}

// Everything decidable from the descriptor alone, shared by isSupported and
// allocate2 so the two can never disagree.
struct Plan {
    oh_gralloc::FormatInfo format;
    uint64_t ohUsage;
};

bool planFor(const OhAllocatorService::BufferDescriptorInfo& d, Plan* plan, AllocationError* why,
             const char** reason) {
    const uint64_t aospUsage = static_cast<uint64_t>(d.usage);
    if (d.width <= 0 || d.height <= 0 || d.layerCount <= 0) {
        *why = AllocationError::BAD_DESCRIPTOR; *reason = "non-positive width/height/layerCount";
        return false;
    }
    // OH AllocInfo has no layer count (design 8: multi-layer has no OH equivalent).
    if (d.layerCount != 1) {
        *why = AllocationError::UNSUPPORTED; *reason = "layerCount > 1";
        return false;
    }
    // A client-reserved region would need memory OH's allocator does not
    // provide alongside the buffer (design 8).
    if (d.reservedSize != 0) {
        *why = AllocationError::UNSUPPORTED; *reason = "reservedSize != 0";
        return false;
    }
    if (!d.additionalOptions.empty()) {
        *why = AllocationError::UNSUPPORTED; *reason = "additionalOptions present";
        return false;
    }
    auto fmt = oh_gralloc::resolveFormat(d.format, aospUsage);
    if (!fmt) {
        *why = AllocationError::UNSUPPORTED; *reason = "pixel format has no OH counterpart";
        return false;
    }
    if (fmt->ohFormat == oh_gralloc::kOhFmtBlob && d.height != 1) {
        *why = AllocationError::BAD_DESCRIPTOR; *reason = "BLOB requires height 1";
        return false;
    }
    auto ohUsage = oh_gralloc::mapUsage(aospUsage);
    if (!ohUsage) {
        *why = AllocationError::UNSUPPORTED; *reason = "usage bit without OH counterpart";
        return false;
    }
    plan->format = *fmt;
    plan->ohUsage = *ohUsage;
    return true;
}

std::string descriptorName(const OhAllocatorService::BufferDescriptorInfo& d) {
    const char* p = reinterpret_cast<const char*>(d.name.data());
    return std::string(p, strnlen(p, d.name.size()));
}

}  // namespace

// ---------------------------------------------------------------------------
::android::sp<::android::IBinder> OhAllocatorService::platformBinder() {
    static std::shared_ptr<OhAllocatorService> sService = ::ndk::SharedRefBase::make<OhAllocatorService>();
    static ::ndk::SpAIBinder sBinder = sService->asBinder();
    return AIBinder_toPlatformBinder(sBinder.get());
}

OhAllocatorService::OhAllocatorService() {
    LOGI("IAllocator/default: in-process instance created (pid %{public}d), mapper suffix \"oh\"",
         getpid());
}

ScopedAStatus OhAllocatorService::allocate(const std::vector<uint8_t>& /*descriptor*/,
                                           int32_t count, AllocationResult* /*result*/) {
    LOGW("allocate(byte[] descriptor, count %{public}d): mapper@4 descriptor blob is not "
         "accepted by this allocator (AIMapper V5 callers use allocate2) -> UNSUPPORTED", count);
    return allocError(AllocationError::UNSUPPORTED);
}

ScopedAStatus OhAllocatorService::isSupported(const BufferDescriptorInfo& d, bool* result) {
    Plan plan{};
    AllocationError why = AllocationError::UNSUPPORTED;
    const char* reason = "";
    *result = planFor(d, &plan, &why, &reason);
#if OH_GRALLOC_DIAG
    LOGI("isSupported %{public}dx%{public}d fmt %{public}d usage 0x%{public}llx -> %{public}s%{public}s",
         d.width, d.height, static_cast<int32_t>(d.format),
         static_cast<unsigned long long>(static_cast<uint64_t>(d.usage)),
         *result ? "true" : "false: ", *result ? "" : reason);
#endif
    return ScopedAStatus::ok();
}

ScopedAStatus OhAllocatorService::getIMapperLibrarySuffix(std::string* result) {
    *result = "oh";
    return ScopedAStatus::ok();
}

ScopedAStatus OhAllocatorService::allocate2(const BufferDescriptorInfo& d, int32_t count,
                                            AllocationResult* result) {
    const std::string name = descriptorName(d);
    const uint64_t aospUsage = static_cast<uint64_t>(d.usage);
    if (count <= 0) {
        LOGE("allocate2 '%{public}s': count %{public}d -> BAD_DESCRIPTOR", name.c_str(), count);
        return allocError(AllocationError::BAD_DESCRIPTOR);
    }
    Plan plan{};
    AllocationError why = AllocationError::UNSUPPORTED;
    const char* reason = "";
    if (!planFor(d, &plan, &why, &reason)) {
        LOGE("allocate2 '%{public}s' %{public}dx%{public}d layers %{public}d fmt %{public}d "
             "usage 0x%{public}llx refused: %{public}s",
             name.c_str(), d.width, d.height, d.layerCount, static_cast<int32_t>(d.format),
             static_cast<unsigned long long>(aospUsage), reason);
        return allocError(why);
    }

    AllocationResult out;
    out.buffers.reserve(static_cast<size_t>(count));
    for (int32_t i = 0; i < count; ++i) {
        OHOS::sptr<OHOS::SurfaceBuffer> sb = OHOS::SurfaceBuffer::Create();
        if (sb == nullptr) {
            LOGE("allocate2 '%{public}s': SurfaceBuffer::Create failed", name.c_str());
            return allocError(AllocationError::NO_RESOURCES);
        }
        OHOS::BufferRequestConfig cfg{};
        cfg.width = d.width;
        cfg.height = d.height;
        cfg.strideAlignment = 0x8;  // OH's own default (native_buffer.cpp OH_NativeBuffer_Alloc)
        cfg.format = plan.format.ohFormat;
        cfg.usage = plan.ohUsage;
        cfg.timeout = 0;
#if OH_GRALLOC_DIAG
        LOGI("allocate2 '%{public}s' [%{public}d]: OH Alloc w %{public}d h %{public}d fmt %{public}d "
             "usage 0x%{public}llx", name.c_str(), i, cfg.width, cfg.height, cfg.format,
             static_cast<unsigned long long>(cfg.usage));
#endif
        // GSError lives in namespace OHOS in the staged graphic_2d copy of
        // graphic_common_c.h that wins on this TU's include path (src-wm).
        const OHOS::GSError gs = sb->Alloc(cfg);
        if (gs != OHOS::GSERROR_OK) {
            const AllocationError e = (gs == OHOS::GSERROR_INVALID_ARGUMENTS) ? AllocationError::BAD_DESCRIPTOR
                                    : (gs == OHOS::GSERROR_NOT_SUPPORT)       ? AllocationError::UNSUPPORTED
                                                                              : AllocationError::NO_RESOURCES;
            LOGE("allocate2 '%{public}s' %{public}dx%{public}d: OH SurfaceBuffer::Alloc(fmt %{public}d, "
                 "usage 0x%{public}llx) = %{public}d", name.c_str(), d.width, d.height, cfg.format,
                 static_cast<unsigned long long>(cfg.usage), static_cast<int>(gs));
            return allocError(e);
        }
        const BufferHandle* bh = sb->GetBufferHandle();
        if (bh == nullptr || bh->fd < 0 || bh->size <= 0) {
            LOGE("allocate2 '%{public}s': OH returned no usable BufferHandle", name.c_str());
            return allocError(AllocationError::NO_RESOURCES);
        }
        // OH stride is in bytes, AOSP STRIDE in pixels.  A stride that is not a
        // whole number of pixels cannot be expressed to the caller: refuse it
        // rather than round.
        if (bh->stride <= 0 || (bh->stride % static_cast<int32_t>(plan.format.bytesPerPixel)) != 0) {
            LOGE("allocate2 '%{public}s': OH stride %{public}d bytes is not a multiple of %{public}u "
                 "bytes/pixel (fmt %{public}d)", name.c_str(), bh->stride, plan.format.bytesPerPixel,
                 plan.format.ohFormat);
            return allocError(AllocationError::NO_RESOURCES);
        }

        // dup every fd: the SurfaceBuffer frees OH's own copies when sb dies.
        const int numFds = 1 + static_cast<int>(bh->reserveFds);
        std::vector<int> fds;
        fds.reserve(static_cast<size_t>(numFds));
        bool dupOk = true;
        for (int k = 0; k < numFds; ++k) {
            const int src = (k == 0) ? bh->fd : bh->reserve[k - 1];
            const int nfd = fcntl(src, F_DUPFD_CLOEXEC, 0);
            if (nfd < 0) { dupOk = false; break; }
            fds.push_back(nfd);
        }
        if (!dupOk) {
            for (int fd : fds) close(fd);
            LOGE("allocate2 '%{public}s': dup of OH buffer fd failed: %{public}s", name.c_str(),
                 strerror(errno));
            return allocError(AllocationError::NO_RESOURCES);
        }

        oh_gralloc::BufferDesc desc;
        desc.width = d.width;
        desc.height = d.height;
        desc.strideBytes = bh->stride;
        desc.stridePixels = bh->stride / static_cast<int32_t>(plan.format.bytesPerPixel);
        desc.size = bh->size;
        desc.ohFormat = plan.format.ohFormat;
        desc.aospFormat = static_cast<int32_t>(d.format);
        desc.aospUsage = aospUsage;
        desc.ohUsage = plan.ohUsage;
        desc.bufferId = oh_gralloc::nextBufferId();
        desc.dataspace = 0;  // Dataspace::UNKNOWN until a producer sets it
        desc.name = name;
        const int numOhInts = static_cast<int>(bh->reserveInts);
        // NativeHandle takes the fds (ScopedFileDescriptor closes them with the
        // AllocationResult); libui dup's them out with dupFromAidl.
        NativeHandle aidlHandle;
        for (int fd : fds) aidlHandle.fds.emplace_back(fd);
        aidlHandle.ints = oh_gralloc::encodeInts(desc, &bh->reserve[bh->reserveFds], numOhInts);
        out.buffers.push_back(std::move(aidlHandle));

        if (i == 0) out.stride = desc.stridePixels;
        LOGI("allocate2 '%{public}s' %{public}dx%{public}d fmt %{public}d->OH %{public}d usage "
             "0x%{public}llx->OH 0x%{public}llx: stride %{public}d B (%{public}d px) size %{public}d "
             "fds %{public}d ints %{public}d id 0x%{public}llx",
             name.c_str(), d.width, d.height, static_cast<int32_t>(d.format), desc.ohFormat,
             static_cast<unsigned long long>(aospUsage), static_cast<unsigned long long>(plan.ohUsage),
             desc.strideBytes, desc.stridePixels, desc.size, numFds,
             static_cast<int>(oh_gralloc::kHeaderInts) + numOhInts,
             static_cast<unsigned long long>(desc.bufferId));
    }
    *result = std::move(out);
    return ScopedAStatus::ok();
}

}  // namespace gralloc
}  // namespace adapter
