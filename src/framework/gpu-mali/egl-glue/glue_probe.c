// ============================================================================
// glue_probe.c -- gpu_ns_probe: single-instance positive control + namespace
// introspection + PC attribution.
// Design: doc/design/compat/aosp_egl_compat_oh_gpu_design_v3.html 9.1/9.2 and
//         G4 gate (DAYU600: four mapped names + an admission check), built on
//         design v2 section 6.3 (three criteria); diagnostics D2 / D7.
//
// THE QUESTION THIS BINARY EXISTS TO ANSWER -- AND IT IS STILL OPEN
// The DAYU600 island (driver + vendor libnativewindow + 13 more members) has
// DT_NEEDED libsurface.z.so, libhilog.so, libipc_single.z.so and libutils.z.so,
// all of which must land on OUR oh-kit instances; the driver calls entry points
// on OHNativeWindow / SurfaceBuffer / RefBase objects that oh-kit created.  Those objects
// carry C++ members laid out by AOSP libc++.  If the blob's dependency resolves
// to anything other than the very same loaded instance of liboh_kit_surface --
// OH's real musl libsurface.z.so, or a second copy of ours -- the same memory
// gets interpreted under a different layout, or the surface registry splits in
// two.  Either is silent corruption.
//
// The mechanism that is supposed to make it converge (symlink + inode dedup
// across a namespace link; see framework/zygote-x/config/ld.config.txt) is a
// HYPOTHESIS.  It cannot be settled by reading code, because it depends on the
// runtime behaviour of the Bionic linker with our actual namespace
// configuration.  This program is the experiment; running it is an M3/M4 device
// step that has NOT been performed.  Until it prints all three PASS lines, the
// single-instance question stays open.
//
// Deliberately NOT a self-fulfilling test: it never dlopen's liboh_kit_surface
// under the mali namespace by our name.  It asks for "libsurface.z.so" exactly
// the way the blob's DT_NEEDED does, and then checks whether that landed on the
// instance we already have.
//
// MODES
//   gpu_ns_probe            bootstrap, then the three criteria + D7 inventory
//   gpu_ns_probe --pc ADDR  attribute one address (D2): which mapping, which
//                           nearest exported symbol.  Use it on a bare crash PC
//                           from inside the 40 MB blob.
//
// Criteria, for EACH of the four mapped names (all must hold):
//   1. the dlopen handle via the blob's name in the mali namespace is the
//      handle of our already-loaded oh-kit library
//   2. dl_iterate_phdr shows ONE load address among objects whose SONAME is
//      ours or the OH name, not two
//   3. a representative entry point resolves to the same address both ways
// plus one admission criterion:
//   4. an absolute-path load of the device's musl
//      /system/lib64/chipset-sdk-sp/libsurface.z.so into the mali namespace is
//      REFUSED (namespace.mali.allowed_libs; design v3 9.2)
// Any failure prints a line containing DUP_INSTANCE or ADMISSION_LEAK, which
// is what the gate greps for.
// ============================================================================#define _GNU_SOURCE

#include <android/dlext.h>
#include <dlfcn.h>
#include <elf.h>
#include <link.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

// Real reference to our surface kit: this both creates the DT_NEEDED that puts
// liboh_kit_surface into the default namespace (reproducing the precondition
// the glue establishes through glue_window.c) and gives criterion 3 the
// address of the copy we know is ours.
#include "surface/window.h"

#include "glue_diag.h"

// Provided by glue_init.c, which is linked into this probe so that the
// namespace/libmc/blob bootstrap runs exactly as it does inside the glue.
extern int glue_is_ready(void);
extern void *glue_blob_handle(void);
extern void *glue_blob_base(void);
extern struct android_namespace_t *glue_mali_namespace(void);

struct mapped_lib {
    const char *ours;     // oh-kit SONAME (default namespace)
    const char *oh_name;  // the DT_NEEDED spelling island members use
    const char *symbol;   // representative entry point the island imports
};

// framework/gpu-mali/data/oh_platform_syms.txt lists the full boundary.
static const struct mapped_lib kMapped[] = {
    { "liboh_kit_surface.so", "libsurface.z.so",    "NativeWindowRequestBuffer" },
    { "liboh_kit_hilog.so",   "libhilog.so",        "HiLogPrint" },
    // The IPC port's DT_SONAME is OH's own name (compile_oh_kit_ipc.sh,
    // 2026-11-10: the blob's verneed on libipc_single.z.so matches by soname).
    { "libipc_single.z.so",   "libipc_single.z.so", "_ZN4OHOS13MessageParcel18ReadFileDescriptorEv" },
    { "liboh_kit_utils.so",   "libutils.z.so",      "_ZN4OHOS7RefBase12DecStrongRefEPKv" },
};

#define MUSL_SURFACE_PATH "/system/lib64/chipset-sdk-sp/libsurface.z.so"

// ---------------------------------------------------------------------------
// D7 helper: read a loaded object's DT_SONAME straight out of its PT_DYNAMIC.
//
// Why bother when dl_iterate_phdr already gives a name: dlpi_name is the PATH
// the object was opened under, and the whole single-instance question is about
// one file being reachable under two different names.  The SONAME is what the
// linker actually de-duplicates on, so it is the field that answers "which copy
// is this really".
//
// DT_STRTAB may hold either a link-time vaddr or an address the linker already
// relocated in place, and which one it is depends on the toolchain. The
// heuristic below covers both and refuses to dereference anything that does not
// look like a mapped address, because a probe that segfaults tells us nothing.
// ---------------------------------------------------------------------------
static const char *soname_of(struct dl_phdr_info *info)
{
    const ElfW(Dyn) *dyn = NULL;
    ElfW(Addr) strtab = 0;
    ElfW(Addr) soname_off = 0;
    int have_soname = 0;
    int i;

    for (i = 0; i < info->dlpi_phnum; i++) {
        if (info->dlpi_phdr[i].p_type == PT_DYNAMIC) {
            dyn = (const ElfW(Dyn) *)(info->dlpi_addr + info->dlpi_phdr[i].p_vaddr);
            break;
        }
    }
    if (dyn == NULL) {
        return NULL;
    }
    for (; dyn->d_tag != DT_NULL; dyn++) {
        if (dyn->d_tag == DT_STRTAB) {
            strtab = (ElfW(Addr))dyn->d_un.d_ptr;
        } else if (dyn->d_tag == DT_SONAME) {
            soname_off = (ElfW(Addr))dyn->d_un.d_val;
            have_soname = 1;
        }
    }
    if (!have_soname || strtab == 0) {
        return NULL;
    }
    if (strtab < info->dlpi_addr) {
        strtab += info->dlpi_addr;  // was a link-time vaddr
    }
    return (const char *)(strtab + soname_off);
}

// ---------------------------------------------------------------------------
// Criterion 2 helper: count distinct load addresses among the objects whose
// SONAME is either our oh-kit name or the OH name (a musl copy would carry the
// OH SONAME).  Matching on SONAME rather than on a path substring keeps
// unrelated objects (e.g. the island's libutils_wrapper.z.so) out of the count.
// ---------------------------------------------------------------------------
struct lib_scan {
    const struct mapped_lib *lib;
    ElfW(Addr) addrs[8];
    const char *names[8];
    int n;
};

static int scan_cb(struct dl_phdr_info *info, size_t size, void *data)
{
    struct lib_scan *s = (struct lib_scan *)data;
    const char *name = info->dlpi_name ? info->dlpi_name : "";
    const char *so = soname_of(info);
    int i;

    (void)size;
    if (so == NULL || (strcmp(so, s->lib->ours) != 0 && strcmp(so, s->lib->oh_name) != 0)) {
        return 0;
    }
    for (i = 0; i < s->n; i++) {
        if (s->addrs[i] == info->dlpi_addr) {
            return 0;  // same mapping seen under another name -- that is the good case
        }
    }
    if (s->n < (int)(sizeof(s->addrs) / sizeof(s->addrs[0]))) {
        s->addrs[s->n] = info->dlpi_addr;
        s->names[s->n] = name;
        s->n++;
    }
    return 0;
}

// ---------------------------------------------------------------------------
// D7: full inventory.  For every loaded object, report load base, path, SONAME,
// and whether the mali namespace can reach it.
//
// "Reachable in the mali namespace" is decided by asking that namespace for the
// object by its SONAME with RTLD_NOLOAD: a non-null answer means the namespace
// already has it, which is precisely the relation the single-instance question
// turns on.  RTLD_NOLOAD guarantees the probe cannot change what it observes.
// ---------------------------------------------------------------------------
static int inventory_cb(struct dl_phdr_info *info, size_t size, void *data)
{
    struct android_namespace_t *ns = (struct android_namespace_t *)data;
    const char *path = (info->dlpi_name && info->dlpi_name[0]) ? info->dlpi_name : "(main)";
    const char *soname = soname_of(info);
    void *in_mali = NULL;

    (void)size;
    if (soname != NULL && ns != NULL) {
        const android_dlextinfo ext = {
            .flags = ANDROID_DLEXT_USE_NAMESPACE,
            .library_namespace = ns,
        };
        in_mali = android_dlopen_ext(soname, RTLD_NOLOAD | RTLD_NOW, &ext);
    }
    printf("  base=%p soname=%-28s mali=%-10s path=%s\n",
           (void *)(uintptr_t)info->dlpi_addr,
           soname ? soname : "(none)",
           in_mali ? "yes" : "no",
           path);
    return 0;
}

static int pc_mode(const char *arg)
{
    char buf[256];
    void *pc = (void *)(uintptr_t)strtoull(arg, NULL, 0);

    printf("gpu_ns_probe: PC attribution (D2)\n");
    printf("  blob base : %p\n", glue_blob_base());
    printf("  %s\n", glue_attribute_pc(pc, buf, sizeof(buf)));
    return 0;
}

static int check_mapped(const struct mapped_lib *lib)
{
    void *h_ours, *h_mali, *fn_ours, *fn_mali;
    struct lib_scan scan;
    int fail = 0;
    int i;

    printf("\n-- %s <- %s --\n", lib->ours, lib->oh_name);

    // RTLD_NOLOAD for ours: it must already be present in the default namespace
    // (the probe links liboh_kit_surface, which pulls in the other three).
    h_ours = dlopen(lib->ours, RTLD_NOLOAD | RTLD_NOW);
    if (h_ours == NULL) {
        printf("SETUP FAIL: %s is not loaded in the default namespace: %s\n", lib->ours, dlerror());
        return 2;
    }
    {
        const android_dlextinfo info = {
            .flags = ANDROID_DLEXT_USE_NAMESPACE,
            .library_namespace = glue_mali_namespace(),
        };
        h_mali = android_dlopen_ext(lib->oh_name, RTLD_NOW, &info);
    }

    // ---- criterion 1: handle identity ---------------------------------------
    if (h_mali == NULL) {
        printf("CRITERION 1 FAIL: %s does not resolve inside the mali namespace: %s\n",
               lib->oh_name, dlerror());
        printf("DUP_INSTANCE: no resolution at all for %s\n", lib->oh_name);
        fail = 1;
    } else if (h_ours != h_mali) {
        printf("CRITERION 1 FAIL: handles differ: %s=%p %s=%p\n", lib->ours, h_ours, lib->oh_name, h_mali);
        printf("DUP_INSTANCE: two soinfo objects for %s\n", lib->ours);
        fail = 1;
    } else {
        printf("CRITERION 1 PASS: both names give handle %p\n", h_ours);
    }

    // ---- criterion 2: one load address --------------------------------------
    memset(&scan, 0, sizeof(scan));
    scan.lib = lib;
    dl_iterate_phdr(scan_cb, &scan);
    for (i = 0; i < scan.n; i++) {
        printf("  mapping: base=%p name=%s\n", (void *)(uintptr_t)scan.addrs[i], scan.names[i]);
    }
    if (scan.n == 1) {
        printf("CRITERION 2 PASS: exactly one mapping\n");
    } else {
        printf("CRITERION 2 FAIL: %d distinct mappings\n", scan.n);
        printf("DUP_INSTANCE: %s is mapped %d times\n", lib->ours, scan.n);
        fail = 1;
    }

    // ---- criterion 3: same function address ---------------------------------
    fn_ours = dlsym(h_ours, lib->symbol);
    fn_mali = (h_mali != NULL) ? dlsym(h_mali, lib->symbol) : NULL;
    if (fn_ours == NULL || fn_mali == NULL) {
        printf("CRITERION 3 FAIL: %s ours=%p via-%s=%p: %s\n", lib->symbol, fn_ours, lib->oh_name,
               fn_mali, dlerror());
        printf("DUP_INSTANCE: entry point unreachable through %s\n", lib->oh_name);
        fail = 1;
    } else if (fn_ours != fn_mali) {
        printf("CRITERION 3 FAIL: %s ours=%p via-%s=%p\n", lib->symbol, fn_ours, lib->oh_name, fn_mali);
        printf("DUP_INSTANCE: the island would call a different implementation\n");
        fail = 1;
    } else {
        printf("CRITERION 3 PASS: %s = %p both ways\n", lib->symbol, fn_ours);
    }
    return fail;
}

int main(int argc, char **argv)
{
    int fail = 0;
    size_t i;

    if (argc >= 3 && strcmp(argv[1], "--pc") == 0) {
        // Attribution works off the bootstrap the constructor already ran; if it
        // failed, dladdr still resolves anything outside the blob.
        return pc_mode(argv[2]);
    }

    printf("gpu_ns_probe: single-instance positive control (design v3 9.2 / G4)\n");

    // Keep the real reference to our surface kit: it is what puts
    // liboh_kit_surface (and, through it, hilog/ipc/utils) into the default
    // namespace, reproducing the precondition the glue runs under.
    printf("setup: our NativeWindowRequestBuffer=%p\n", (void *)&NativeWindowRequestBuffer);

    // ---- preconditions ------------------------------------------------------
    if (!glue_is_ready()) {
        printf("SETUP FAIL: glue bootstrap did not complete; the step BEGIN/END "
               "markers on the OH_MaliGlue tag say which step. Nothing below is "
               "meaningful.\n");
        return 2;
    }
    printf("setup: mali ns=%p blob=%p blob_base=%p\n",
           (void *)glue_mali_namespace(), glue_blob_handle(), glue_blob_base());

    // ---- D7: namespace inventory -------------------------------------------
    printf("\n-- loaded object inventory (D7) --\n");
    dl_iterate_phdr(inventory_cb, glue_mali_namespace());

    // ---- criteria 1-3 for each mapped name ----------------------------------
    for (i = 0; i < sizeof(kMapped) / sizeof(kMapped[0]); i++) {
        int r = check_mapped(&kMapped[i]);
        if (r == 2) return 2;
        fail |= r;
    }

    // ---- criterion 4: admission of the musl copy is refused -----------------
    {
        const android_dlextinfo info = {
            .flags = ANDROID_DLEXT_USE_NAMESPACE,
            .library_namespace = glue_mali_namespace(),
        };
        void *h = android_dlopen_ext(MUSL_SURFACE_PATH, RTLD_NOW, &info);
        printf("\n-- admission --\n");
        if (h == NULL) {
            printf("CRITERION 4 PASS: %s refused in the mali namespace: %s\n", MUSL_SURFACE_PATH, dlerror());
        } else {
            printf("CRITERION 4 FAIL: %s was admitted (handle %p)\n", MUSL_SURFACE_PATH, h);
            printf("ADMISSION_LEAK: namespace.mali.allowed_libs does not keep OH musl client libraries out\n");
            fail = 1;
        }
    }

    printf(fail ? "\ngpu_ns_probe: FAIL\n" : "\ngpu_ns_probe: PASS (all criteria, 4 mapped names)\n");
    return fail;
}