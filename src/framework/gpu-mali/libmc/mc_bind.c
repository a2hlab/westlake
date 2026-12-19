// ============================================================================
// mc_bind.c -- the binding table of libmc, plus the loud-fail trap.
// Design: doc/design/compat/aosp_egl_compat_oh_gpu_design_v3.html ch8 (arm64)
//
// libmc carries ZERO DT_NEEDED on purpose: inside the Mali linker namespace it
// is loaded under the name "libc.so", so a dependency on the real Bionic
// libc.so would be a self-reference.  Consequently nothing in this library may
// call an external function -- not even abort() or write().  The failure path
// below therefore issues raw aarch64 syscalls and ends in an undefined
// instruction.
//
// The real addresses arrive through mc_bind(), which the EGL glue calls once
// (via the generated mc_backend_fill.c) right after dlopen'ing libmc and
// before the Mali blob is loaded.  Until then every slot points at
// mc_unbound_trap, so an out-of-order initialisation fails loudly and
// immediately instead of jumping to address 0.
//
// DIAGNOSTICS (M3 diagnostics D3 / D4 / D6)
//   D3  mc_bind also receives a LOGGER from the glue.  A raw write(2) to fd 2 is
//       the only channel this library can reach on its own, and it carries no
//       tag; once the logger is installed every libmc message goes out through
//       hilog with the rest of the GPU bring-up.  The raw write stays as the
//       fallback for anything happening before the logger exists -- and,
//       deliberately, on the fatal path, where being able to complain at all
//       matters more than being pretty.
//   D4  mc_bind reports success UNCONDITIONALLY.  Project rule
//       feedback_silence_needs_positive_control: "the probe printed nothing" is
//       not evidence that the code did not run unless the channel has been shown
//       to make noise.  This line is that proof for everything downstream.
//   D6  With MC_BIND_FLAG_CENSUS the slots receive counting trampolines instead
//       of bare addresses (generated mc_census.S), and mc_dump_census() reports
//       which backends the blob actually reached.  The thunks are untouched --
//       this is a freebie of the table-driven design.
// ============================================================================
#include <stddef.h>
#include "mc_slots.h"

// Keep in step with the generated mc_backend_fill.c.
typedef void (*mc_log_fn)(int level, const char *msg);

#define MC_BIND_FLAG_CENSUS 1u

// hilog levels, so the injected logger can pass them straight through.
#define MC_LV_INFO  4
#define MC_LV_WARN  5
#define MC_LV_ERROR 6

static void mc_unbound_trap(void);

// Hidden so the generated thunks in mc_forward.S can reach it PC-relative,
// with no GOT entry and therefore no dynamic relocation against a libc we do
// not link.  Pre-filled with the trap: "not bound yet" must never be silent.
__attribute__((visibility("hidden")))
void *mc_slots[MC_SLOT_COUNT] = {
    [0 ... MC_SLOT_COUNT - 1] = (void *)(void (*)(void))mc_unbound_trap,
};

// Census state (D6).  mc_real holds the true backend address while a counting
// trampoline occupies the slot; mc_counts is the tally the trampolines bump.
__attribute__((visibility("hidden"))) void *mc_real[MC_SLOT_COUNT];
__attribute__((visibility("hidden"))) unsigned mc_counts[MC_SLOT_COUNT];

static mc_log_fn mc_logger;
static int mc_census_on;

// ---------------------------------------------------------------------------
// Freestanding diagnostics: raw syscalls only.
// ---------------------------------------------------------------------------
// aarch64 Linux: syscall number in x8, arguments in x0..x5, result in x0.
// __NR_write is 64 in the asm-generic table arm64 uses.
#define MC_NR_WRITE 64

static long mc_raw_write(int fd, const char *buf, unsigned long len)
{
    register long x8 __asm__("x8") = MC_NR_WRITE;
    register long x0 __asm__("x0") = (long)fd;
    register long x1 __asm__("x1") = (long)buf;
    register long x2 __asm__("x2") = (long)len;
    __asm__ volatile("svc #0"
                     : "+r"(x0)
                     : "r"(x8), "r"(x1), "r"(x2)
                     : "memory");
    return x0;
}

static unsigned long mc_strlen(const char *s)
{
    unsigned long n = 0;
    while (s[n]) n++;
    return n;
}

// D3: prefer the injected logger; fall back to the raw write when there is no
// logger yet.
static void mc_say_at(int level, const char *s)
{
    if (mc_logger != 0) {
        mc_logger(level, s);
        return;
    }
    mc_raw_write(2, s, mc_strlen(s));
}

static void mc_say(const char *s)
{
    mc_say_at(MC_LV_ERROR, s);
}

// ---------------------------------------------------------------------------
// Tiny freestanding string helpers for the census report.  Everything here has
// to work without libc, so decimal formatting is done by hand.
// ---------------------------------------------------------------------------
static char *mc_put(char *p, char *end, const char *s)
{
    while (*s && p < end - 1) *p++ = *s++;
    return p;
}

static char *mc_put_u(char *p, char *end, unsigned v)
{
    char tmp[12];
    int n = 0;
    do { tmp[n++] = (char)('0' + (v % 10u)); v /= 10u; } while (v != 0);
    while (n > 0 && p < end - 1) *p++ = tmp[--n];
    return p;
}

// A musl-ABI symbol was called before the glue bound the backend.  There is no
// safe way to continue: the caller expects a real libc.  Say so and stop at an
// undefined instruction so the crash lands on this frame.
//
// This one deliberately uses the RAW channel as well as the logger: an
// out-of-order initialisation is exactly the situation in which the logger may
// not exist yet, and a silent abort here would be the hardest possible failure
// to diagnose -- the same class of trap as the async_safe_fatal message that
// vanishes into a non-existent /dev/socket/logdw on this device.
static void mc_unbound_trap(void)
{
    static const char msg[] =
        "libmc: FATAL: musl-ABI call before mc_bind(); the EGL glue must call "
        "mc_backend_fill() before loading the Mali blob\n";
    mc_raw_write(2, msg, sizeof(msg) - 1);
    if (mc_logger != 0) {
        mc_logger(MC_LV_ERROR, msg);
    }
    __builtin_trap();
}

// ---------------------------------------------------------------------------
// D6: the census report.  Exported so the glue can call it -- the glue is the
// only party that knows when a run is far enough along to be worth reporting.
// ---------------------------------------------------------------------------
__attribute__((visibility("default")))
void mc_dump_census(void)
{
    char line[160];
    char *p, *end;
    unsigned called = 0;
    size_t i;

    if (!mc_census_on) {
        mc_say_at(MC_LV_WARN,
                  "libmc: census not enabled (set OH_MALI_MC_CENSUS=1 before the "
                  "driver loads)\n");
        return;
    }
    for (i = 0; i < MC_SLOT_COUNT; i++) {
        if (mc_counts[i] == 0) {
            continue;
        }
        called++;
        end = line + sizeof(line);
        p = mc_put(line, end, "libmc census: ");
        p = mc_put(p, end, mc_names[i]);
        p = mc_put(p, end, " = ");
        p = mc_put_u(p, end, mc_counts[i]);
        p = mc_put(p, end, "\n");
        *p = 0;
        mc_say_at(MC_LV_INFO, line);
    }
    end = line + sizeof(line);
    p = mc_put(line, end, "libmc census: ");
    p = mc_put_u(p, end, called);
    p = mc_put(p, end, " of ");
    p = mc_put_u(p, end, (unsigned)MC_SLOT_COUNT);
    p = mc_put(p, end, " backends were actually called\n");
    *p = 0;
    mc_say_at(MC_LV_INFO, line);
}

// ---------------------------------------------------------------------------
// The one entry point the glue calls.
// ---------------------------------------------------------------------------
// Data objects (environ, stdin/stdout/stderr, __progname, __stack_chk_guard)
// cannot be forwarded with a jump: libmc has to own storage for each and put
// Bionic's value in it.  That copy can only happen once every slot holds a
// real address, so it hangs off the end of a successful mc_bind().  Defined in
// mc_data.c, hidden, and reached PC-relative -- no GOT, no relocation.
__attribute__((visibility("hidden"))) void mc_data_fill(void);
// Returns 0 on success, -1 if the caller's table does not match the table this
// libmc was generated against (which means the generator and the glue were
// built from different libmc_symbols.tsv revisions -- a build-graph error, not
// a runtime condition).
__attribute__((visibility("default")))
int mc_bind(void *const *addrs, size_t n, mc_log_fn logger, unsigned flags)
{
    size_t i;

    // Install the logger FIRST, so even the rejection messages below go out
    // through the good channel when one was offered.
    mc_logger = logger;

    if (addrs == NULL || n != (size_t)MC_SLOT_COUNT) {
        mc_say("libmc: FATAL: mc_bind() table size mismatch; libmc and the "
               "glue were generated from different libmc_symbols.tsv\n");
        return -1;
    }
    for (i = 0; i < n; i++) {
        if (addrs[i] == NULL) {
            mc_say("libmc: FATAL: mc_bind() received a NULL backend address\n");
            return -1;
        }
    }

    // Two passes on purpose: nothing is installed until the whole table has
    // been validated, so a rejected table leaves every slot on the trap rather
    // than half bound.
    mc_census_on = (flags & MC_BIND_FLAG_CENSUS) != 0u;
    for (i = 0; i < n; i++) {
        mc_real[i] = addrs[i];
        mc_counts[i] = 0;
        mc_slots[i] = mc_census_on ? mc_census_table[i] : addrs[i];
    }

    mc_data_fill();

    // D4: unconditional positive control.  Anything downstream that reports
    // "no libmc output" can now be read as a real absence rather than as a
    // dead channel.
    mc_say_at(MC_LV_INFO,
              mc_census_on
                  ? "libmc: bound, census ON (slots hold counting trampolines)\n"
                  : "libmc: bound, census off\n");
    return 0;
}
