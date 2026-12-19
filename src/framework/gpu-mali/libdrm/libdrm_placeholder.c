// ============================================================================
// libdrm_placeholder.c -- the entire content of the mali island's libdrm.so.
// Design: doc/design/compat/aosp_egl_compat_oh_gpu_design_v2.html section 6.4
//         (class C, "load-only") and the deployment layout in section 6.6.
//
// WHY A FILE THAT DOES NOTHING IS THE CORRECT ANSWER HERE, AND NOT A STUB
// The Mali blob carries DT_NEEDED libdrm.so, so the linker must find a file
// under that SONAME or the dlopen of the blob fails outright.  But M1 measured
// the blob against that dependency and found:
//   * ZERO static references -- not one libdrm symbol appears among the blob's
//     403 undefined symbols (framework/gpu-mali/data/mali_dynsym_und.txt), and
//   * NO dlsym path -- the blob's full `strings` table contains no drmIoctl /
//     drmOpen / drm* symbol NAME at all, only the DT_NEEDED string "libdrm.so"
//     itself (framework/gpu-mali/data/README.txt).
// So the requirement on this file is exhaustively "exists and can be loaded".
//
// The No-Stub rule forbids fake implementations that manufacture the appearance
// of working code, hiding a real call behind a default return.  There is no call
// to hide: the count of calls the blob can make into this library is zero, by
// measurement rather than by assumption.  A file that exports nothing cannot
// conceal a call -- if the blob ever did reference a drm symbol, the link would
// fail loudly instead of quietly returning 0.  That is the opposite of a stub.
//
// The library therefore exports NOTHING.  compile-side gates in
// build/inner/gpu/stage_mali_island.sh assert exactly that: SONAME == libdrm.so,
// zero DT_NEEDED, zero exported dynamic symbols.
// ============================================================================

// The one thing in the file is a provenance marker, hidden (so it cannot become
// an export) and `used` (so --gc-sections cannot drop it).  Its purpose is
// forensic: `strings /system/android/lib/mali/libdrm.so` on the device says what
// this file is and where it came from, so nobody has to guess whether the mali
// namespace picked up a real libdrm or ours.
__attribute__((used, visibility("hidden")))
static const char kOhAdapterLibdrmPlaceholder[] =
    "oh-adapter mali island: libdrm.so load-only placeholder. "
    "The Mali blob references zero libdrm symbols (static and dlsym both "
    "measured, M1). Design: doc/design/compat/aosp_egl_compat_oh_gpu_design_v2"
    ".html section 6.4. This file exports nothing on purpose.";
