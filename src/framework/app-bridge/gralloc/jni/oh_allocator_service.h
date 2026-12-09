// OhAllocatorService -- in-process "android.hardware.graphics.allocator.IAllocator/default"
// (AIDL V2, NDK backend).  Design: doc/design/core-service/gralloc_adapter_design.html
// chapters 6 and 7.
//
// Why it exists: AOSP 17 libui's GraphicBufferMapper/GraphicBufferAllocator pick
// Gralloc5 first, which needs this service to be declared and to name the
// stable-C mapper library (getIMapperLibrarySuffix -> "oh" -> mapper.oh.so).
// Without it every GraphicBuffer construction -- starting with ViewRootImpl's
// preInitBufferAllocator warm-up on hwuiTask0 -- dies in
// LOG_ALWAYS_FATAL("gralloc-mapper is missing").
//
// Allocation goes through OH's own client path, the one OH_NativeBuffer_Alloc
// uses: SurfaceBuffer::Create() + Alloc(), which on DAYU600 is an IPC to
// allocator_host (the Unisoc VDI has no passthrough allocation).  The dmabuf fd
// it returns is dup'ed into an AOSP NativeHandle in the shared encoding
// (common/oh_gralloc_format.h) that mapper.oh.so understands.
//
// Served by OhNativeServiceManager as a tier A name through the L2 factory
// (core/jni/oh_native_sm_provider.cpp, OH_BRIDGE_MOD_GRALLOC).
#pragma once

#include <aidl/android/hardware/graphics/allocator/BnAllocator.h>
#include <binder/IBinder.h>
#include <utils/StrongPointer.h>

#include <string>

namespace adapter {
namespace gralloc {

class OhAllocatorService : public ::aidl::android::hardware::graphics::allocator::BnAllocator {
public:
    using AllocationResult = ::aidl::android::hardware::graphics::allocator::AllocationResult;
    using BufferDescriptorInfo = ::aidl::android::hardware::graphics::allocator::BufferDescriptorInfo;

    // Process-wide instance as a platform binder (same holder pattern as
    // MediaResourceManagerAdapter::platformBinder).
    static ::android::sp<::android::IBinder> platformBinder();

    OhAllocatorService();

    // V1 descriptor-blob entry.  libui with AIMapper V5 only calls allocate2;
    // the byte[] descriptor is a mapper@4 encoding that has no meaning here.
    ::ndk::ScopedAStatus allocate(const std::vector<uint8_t>& descriptor, int32_t count,
                                  AllocationResult* result) override;
    ::ndk::ScopedAStatus allocate2(const BufferDescriptorInfo& descriptor, int32_t count,
                                   AllocationResult* result) override;
    ::ndk::ScopedAStatus isSupported(const BufferDescriptorInfo& descriptor, bool* result) override;
    ::ndk::ScopedAStatus getIMapperLibrarySuffix(std::string* result) override;
};

}  // namespace gralloc
}  // namespace adapter
