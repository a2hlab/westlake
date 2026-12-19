/*
 * nar_free_guard.cpp
 *
 * Override of libcore.util.NativeAllocationRegistry.applyFreeFunction.
 *
 * Why this seam exists
 * --------------------
 * Re-registering a native swaps METHOD DISPATCH.  It does not swap a function
 * POINTER that Java already copied out — and SurfaceControl copies one at class
 * initialisation time:
 *
 *     // SurfaceControl.java:499-501
 *     private static final NativeAllocationRegistry sRegistry =
 *             NativeAllocationRegistry.createMalloced(...,
 *                     nativeGetNativeSurfaceControlFinalizer());
 *
 * That static initialiser runs before liboh_adapter_bridge.so registers
 * anything, so the pointer it stores is libandroid_runtime's finalizer, which
 * treats the handle as a RefBase-derived android::SurfaceControl.  Adapter
 * handles are OhSurfaceControl, so the first GC-driven SurfaceControl.release()
 * faults inside AOSP code.
 *
 * Measured on device 2026-08-10 (starting a second Activity stops the first):
 *
 *     Fatal signal 7 (SIGBUS), code 1 (BUS_ADRALN) fault addr 0x11
 *     #00 android::RefBase::decStrong const+8   (libutils.so)
 *     #02 libcore.util.NativeAllocationRegistry$CleanerThunk.run
 *     #05 android.view.SurfaceControl.release
 *     #06 android.view.ViewRootImpl.destroySurface
 *     #09 android.app.Activity.performStop
 *
 * Note what the logs also showed: the override itself was healthy
 * ("overrode 15/15 SurfaceControl natives", "OVERRIDE CONFIRMED"), yet
 * nativeGetNativeSurfaceControlFinalizer never appeared among adapted calls —
 * it had already been consumed.  Coverage was not the problem; capture order
 * was.  That makes this a distinct member of the blind-cast failure family in
 * surface_adapter_design_v2 §8.1: the method IS covered and still ineffective.
 *
 * The fix is applied where the pointer is USED instead of where it was
 * captured.  Direction 1 held this exact interception point for its own reason
 * (retired android-runtime/src/libcore_util_NativeAllocationRegistry_guard.cpp,
 * which skipped freeFunction == 0 to avoid a call to address 0); direction 2
 * reuses the seam with an exact ownership predicate.
 *
 * Stock AOSP implementation being replaced
 * (libcore/luni/src/main/native/libcore_util_NativeAllocationRegistry.cpp):
 *
 *     static void applyFreeFunction(JNIEnv*, jclass, jlong freeFunction, jlong ptr) {
 *         FreeFunction f = reinterpret_cast<FreeFunction>(freeFunction);
 *         f(reinterpret_cast<void*>(ptr));
 *     }
 *
 * This override is NOT a filter on AOSP behaviour: anything that is not an
 * adapter-owned object is passed through to the original function pointer
 * unchanged.
 */

#include <jni.h>

#include <atomic>
#include <cstdint>

#include "hilog/log.h"

// #undef/#define rather than #ifndef: hilog/log_c.h defines LOG_DOMAIN (0) and
// LOG_TAG (NULL) itself, so an #ifndef guard never fires and the whole TU goes
// silent — domain 0 is rejected at hilog_printf.cpp:286 and a NULL tag at :445.
#undef  LOG_DOMAIN
#define LOG_DOMAIN OH_ADAPTER_DOMAIN_NATIVE
#undef  LOG_TAG
#define LOG_TAG "OH_NARGuard"
#define NAR_TAG "OH_NARGuard"
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)
#define NAR_LOGI(...) LOGI(__VA_ARGS__)
#define NAR_LOGE(...) LOGE(__VA_ARGS__)

namespace oh_adapter {

static std::atomic<bool> g_narGuardInstalled{false};

bool oh_nar_free_guard_installed()
{
    return g_narGuardInstalled.load(std::memory_order_acquire);
}

// surfacecontrol_bridge.cpp: frees the object and returns true when the pointer
// is one of ours.  Set-membership only — it never dereferences a pointer it
// does not own, which matters here because most pointers reaching this function
// belong to AOSP.
bool oh_sc_free_if_ours(void* ptr);
bool oh_der_free_if_ours(void* ptr);

namespace {

using FreeFunction = void (*)(void*);

void NAR_applyFreeFunction(JNIEnv* /*env*/, jclass /*clazz*/,
                           jlong freeFunction, jlong ptr)
{
    void* raw = reinterpret_cast<void*>(static_cast<uintptr_t>(ptr));

    // 1. Adapter-owned object: free it our way regardless of which finalizer
    //    Java captured.  This is the case the guard exists for.
    if (oh_sc_free_if_ours(raw) || oh_der_free_if_ours(raw)) {
        return;
    }

    // 2. Null free function: AOSP would call address 0.  Direction 1 hit this
    //    with adapter natives that returned 0 from their finalizer getters;
    //    keeping the check costs nothing and turns a SIGSEGV at pc=0 into a
    //    named log line.
    if (freeFunction == 0) {
        NAR_LOGE(NAR_TAG ": freeFunction == 0 for ptr=%{public}p — skipped "
                 "(would have called address 0)", raw);
        return;
    }

    // 3. Everything else is AOSP's own allocation: unchanged behaviour.
    reinterpret_cast<FreeFunction>(static_cast<uintptr_t>(freeFunction))(raw);
}

const JNINativeMethod narMethods[] = {
    { "applyFreeFunction", "(JJ)V", reinterpret_cast<void*>(NAR_applyFreeFunction) },
};

}  // namespace

int register_NarFreeGuard(JNIEnv* env)
{
    jclass clazz = env->FindClass("libcore/util/NativeAllocationRegistry");
    if (clazz == nullptr) {
        if (env->ExceptionCheck()) env->ExceptionClear();
        NAR_LOGE(NAR_TAG ": FindClass(libcore/util/NativeAllocationRegistry) failed");
        return JNI_ERR;
    }
    jint rc = env->RegisterNatives(clazz, narMethods,
                                   sizeof(narMethods) / sizeof(narMethods[0]));
    env->DeleteLocalRef(clazz);
    if (rc != JNI_OK || env->ExceptionCheck()) {
        if (env->ExceptionCheck()) {
            env->ExceptionDescribe();
            env->ExceptionClear();
        }
        NAR_LOGE(NAR_TAG ": RegisterNatives failed rc=%{public}d", static_cast<int>(rc));
        return JNI_ERR;
    }
    g_narGuardInstalled.store(true, std::memory_order_release);
    NAR_LOGI(NAR_TAG ": applyFreeFunction override installed");
    return JNI_OK;
}

}  // namespace oh_adapter
