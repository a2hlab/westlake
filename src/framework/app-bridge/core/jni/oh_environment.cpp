/*
 * oh_environment.cpp
 *
 * JNI registration for adapter.core.OHEnvironment via RegisterNatives.
 * Replaces the legacy Java_adapter_OHEnvironment_* / Java_adapter_core_OHEnvironment_*
 * symbol exports that previously lived in framework/core/jni/adapter_bridge.cpp.
 *
 * Class:  adapter/core/OHEnvironment  (BCP - oh-adapter-framework.jar)
 * Registered from adapter_bridge.cpp's JNI_OnLoad via register_OHEnvironment(env).
 *
 * Staged source-set gates (Direction 2, impl plan 5.6 / design §8):
 *   Without OH_BRIDGE_STAGED defined every module is compiled in — the
 *   musl-era full build keeps byte-identical behavior. A staged (Bionic)
 *   build defines OH_BRIDGE_STAGED plus one OH_BRIDGE_MOD_<X> per module
 *   whose jni source set and liboh_shim_* library are linked in this round:
 *   ABILITY (6.1), WM (6.3), MMI (6.6), CES (6.8). Calls into modules that
 *   are compiled out log an explicit "staged out" line and fail honestly —
 *   no silent fake success.
 */

#include "adapter_bridge.h"
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_ABILITY)
#include "oh_ability_manager_client.h"
#include "oh_app_mgr_client.h"
#include "oh_callback_handler.h"
#endif
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_WM)
#include "oh_scene_session_client.h"   // P1.3: SceneBoard main-window client
#endif
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_MMI)
#include "oh_input_bridge.h"
#endif
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_CES)
#include "common_event_subscriber_adapter.h"   // initCommonEventJNI
#endif

#include <android/log.h>
#include <dlfcn.h>
#include <elf.h>
#include <errno.h>
#include <jni.h>
#include <link.h>
#include <mutex>
#include <signal.h>
#include <stdio.h>
#include <string>
#include <string.h>
#include <unistd.h>
#include <cxxabi.h>
#include <exception>
#include <sys/prctl.h>
#include <sys/syscall.h>   // __NR_read for StdioPumpSyscallRead (R-ADP-069)
#include <typeinfo>

#include "ipc_skeleton.h"

#define TAG "OH_EnvJNI"
#define LOG_TAG "OH_EnvJNI"
// B.37 (2026-04-29 EOD+2): direct HiLogPrint bypass for child diagnostics.
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)

// liblog's T-7 Adapter_Probe switch (log/oh_probe.h).  Weak: an older liblog.so
// without the export must still let this library load; the probe then stays off.
extern "C" int oh_adapter_probe_on(void) __attribute__((weak));

using namespace oh_adapter;

// Defined in adapter_bridge.cpp — explicit RegisterNatives for
// AppSchedulerBridge / PackageManagerAdapter (merged-jar era 2026-08-14:
// classes are BCP again; the D2-CL PathClassLoader injection is retired).
extern "C" void adapter_bridge_register_adapter_natives(JNIEnv* env);

namespace {

std::once_flag g_initFlag;
bool g_initialized = false;

// G4 crash probe (2026-08-06): this Bionic child has neither OH faultloggerd
// hooks nor an AOSP tombstone daemon, so any fatal signal kills the process
// without a trace.  Log signal + fault address + pc/lr (resolved to library +
// offset via dladdr) once, restore the previous handler, and return — the
// faulting instruction re-executes under the restored handler, so ART's
// sigchain-based implicit null/stack checks keep working (one logged line per
// signal at most, then the original disposition decides).
//
// OH_CRASH_PROBE_DIAG (default 0): diagnostic switch for this probe, kept in the
// source per CLAUDE.md engineering rule 2.  The platform path is debuggerd
// (linker-installed handler -> crash_dump64, out of process); this probe is the
// fallback for when that path itself yields nothing.  1 = install
// crash_probe_handler on SIGSEGV/SIGBUS/SIGILL/SIGFPE/SIGABRT, log one line of
// context and hand the ORIGINAL siginfo/ucontext to the previous handler.
// Caveat: dladdr() takes the linker lock, so a fault inside the linker can
// deadlock the report -- diagnostic use only.
#ifndef OH_CRASH_PROBE_DIAG
#define OH_CRASH_PROBE_DIAG 1   // TEMPORARILY ON (2026-11-10 forensics); revert to 0
#endif
struct sigaction g_prev_sa[NSIG];

// Every OH_CrashProbe argument is %{public}: hilog masks an unannotated
// argument as <private>, which left the 2026-11-10 forensics capture with no
// signal number, pc or library name at all.
// The OH_CrashProbe lines below call HiLogPrint DIRECTLY and stay outside the
// T-7 switch gate on purpose: they are crash forensics that must reach hilogd
// unconditionally (they are ERROR, so the default W state of the switch would
// admit them anyway, but they must not depend on it).  The OH_Stdio pump is
// a forwarding channel, not a warning: it is gated as INFO under
// -T Adapter_Native (or the real tag: hilog -b I -T OH_Stdio).  Everything
// else in this file goes through LOGx / oh_adapter_log.h.
void crash_probe_log_addr(const char* what, unsigned long addr) {
    Dl_info di;
    if (dladdr(reinterpret_cast<void*>(addr), &di) && di.dli_fname != nullptr) {
        HiLogPrint(LOG_CORE, LOG_ERROR, 0xD000F00u, "OH_CrashProbe", "%{public}s=0x%{public}lx (%{public}s +0x%{public}lx)",
                   what, addr, di.dli_fname,
                   addr - reinterpret_cast<unsigned long>(di.dli_fbase));
    } else {
        HiLogPrint(LOG_CORE, LOG_ERROR, 0xD000F00u, "OH_CrashProbe", "%{public}s=0x%{public}lx (unmapped)",
                   what, addr);
    }
}

// Filled by g4_linkage_selfcheck so the crash handler can re-scan the PLT GOT
// at the moment of death: the slots were all non-zero when the selfcheck ran,
// yet the crashing call reads 0 five milliseconds later — the handler prints
// which slots are zero at crash time to characterize the runtime overwrite.
// PLT relocation record of this ABI: AArch64 uses RELA (DT_PLTREL == DT_RELA),
// ARM32 uses REL.  Both start with {r_offset, r_info}, which is all the scans
// below read.
#if defined(__LP64__)
using PltRel = ElfW(Rela);
#define PLT_R_SYM(info) ELF64_R_SYM(info)
static constexpr ElfW(Sxword) kPltRelTag = DT_RELA;
#else
using PltRel = ElfW(Rel);
#define PLT_R_SYM(info) ELF32_R_SYM(info)
static constexpr ElfW(Sword) kPltRelTag = DT_REL;
#endif
const PltRel* g_jmprel = nullptr;
size_t g_jmprel_count = 0;
const ElfW(Sym)* g_symtab_cache = nullptr;
const char* g_strtab_cache = nullptr;
unsigned long g_bridge_base = 0;

void crash_probe_got_rescan() {
    if (g_jmprel == nullptr || g_bridge_base == 0) {
        return;
    }
    size_t zeroed = 0;
    for (size_t i = 0; i < g_jmprel_count; ++i) {
        const unsigned long* slot = reinterpret_cast<const unsigned long*>(
            g_bridge_base + g_jmprel[i].r_offset);
        if (*slot == 0) {
            ++zeroed;
            if (zeroed <= 8) {
                unsigned symIdx = PLT_R_SYM(g_jmprel[i].r_info);
                HiLogPrint(LOG_CORE, LOG_ERROR, 0xD000F00u, "OH_CrashProbe",
                           "GOT-at-crash ZERO @%{public}p (r_offset=0x%{public}lx) sym=%{public}s",
                           slot, static_cast<unsigned long>(g_jmprel[i].r_offset),
                           g_strtab_cache + g_symtab_cache[symIdx].st_name);
            }
        }
    }
    HiLogPrint(LOG_CORE, LOG_ERROR, 0xD000F00u, "OH_CrashProbe",
               "GOT-at-crash rescan: %{public}zu of %{public}zu slots zero", zeroed, g_jmprel_count);
}

// OH DFX dump-request signal.  hiviewdfx sends SIGDUMP to ask a process for a
// stack dump (ANR/LIFECYCLE_TIMEOUT diagnostics, `hidumper`); it is NOT a
// crash.  A native OH process answers it from DfxSignalHandler, which this
// Bionic process does not link — so its default action (terminate, as for any
// unhandled RT signal) would kill us.
static constexpr int kOhSigDump = 35;

void crash_probe_handler(int sig, siginfo_t* info, void* uctx) {
    unsigned long pc = 0;
    unsigned long lr = 0;
#if defined(__aarch64__)
    ucontext_t* uc = static_cast<ucontext_t*>(uctx);
    pc = uc->uc_mcontext.pc;
    lr = uc->uc_mcontext.regs[30];   // x30 = link register
#elif defined(__arm__)
    ucontext_t* uc = static_cast<ucontext_t*>(uctx);
    pc = uc->uc_mcontext.arm_pc;
    lr = uc->uc_mcontext.arm_lr;
#else
    (void)uctx;
#endif
    // 2026-08-07 device evidence: an OH LIFECYCLE_TIMEOUT made AMS (pid 466)
    // send SIGDUMP, which this probe reported as "fatal signal 35" and then
    // restored to its default disposition — so the NEXT dump request would
    // have killed the process silently, and every ANR looked like a native
    // crash in the logs.  Report dump requests as what they are and keep the
    // handler installed.
    const bool isDumpReq = (sig == kOhSigDump);
    // Thread name at the crash site.  A bare tid cannot be mapped back to a
    // thread once the process is gone, and polling /proc from outside always
    // races the crash -- for a no-message abort the name is often the only
    // thing that says which subsystem died.  prctl(PR_GET_NAME) is a plain
    // read and safe from a signal handler.
    char crashThread[20] = {0};
    prctl(PR_GET_NAME, crashThread, 0, 0, 0);

    HiLogPrint(LOG_CORE, isDumpReq ? LOG_INFO : LOG_ERROR, 0xD000F00u, "OH_CrashProbe",
               "%{public}s signal %{public}d code=%{public}d addr=%{public}p tid=%{public}d thread='%{public}s' sender_pid=%{public}d sender_uid=%{public}d",
               isDumpReq ? "OH DFX dump-request (non-fatal)" : "fatal",
               sig, info ? info->si_code : 0, info ? info->si_addr : nullptr,
               static_cast<int>(gettid()), crashThread,
               info ? static_cast<int>(info->si_pid) : -1,
               info ? static_cast<int>(info->si_uid) : -1);
    if (isDumpReq) {
        // Absorb and stay installed: no fault context to report, and restoring
        // the default disposition would turn the next request into a kill.
        return;
    }
    crash_probe_log_addr("pc", pc);
    crash_probe_log_addr("lr", lr);

    // Frame-pointer backtrace.  pc/lr alone are useless for abort(): both sit
    // inside libc and say nothing about who called it -- every no-message abort
    // seen so far (the Mali first-frame one included) dead-ends there.
    //
    // Walked by hand rather than through _Unwind_Backtrace: the unwinder takes
    // locks and allocates, neither of which is safe from a signal handler that
    // may itself have been entered from inside the allocator.  Reading two
    // words per frame is not.
    //
    // Frame records, as emitted with -fno-omit-frame-pointer:
    //   AArch64 (AAPCS64): fp = x29 points at {saved fp, saved lr}
    //     [fp + 0] = caller's frame pointer, [fp + 8] = return address
    //   ARM32 AAPCS:
    //     [fp - 4] = saved lr (return address into the caller)
    //     [fp - 8] = saved fp (the caller's frame pointer)
    // Guards: stop on a null/misaligned/backwards fp, and cap the depth --
    // a corrupted chain is exactly what a stack-smash looks like, and the
    // handler must not fault a second time while reporting the first fault.
    {
        auto* uc2 = static_cast<ucontext_t*>(uctx);
#if defined(__aarch64__)
        unsigned long fp = uc2 != nullptr ? uc2->uc_mcontext.regs[29] : 0;
        constexpr unsigned long kFpAlignMask = 0x7;
#elif defined(__arm__)
        unsigned long fp = uc2 != nullptr ? uc2->uc_mcontext.arm_fp : 0;
        constexpr unsigned long kFpAlignMask = 0x3;
#else
        (void)uc2;
        unsigned long fp = 0;
        constexpr unsigned long kFpAlignMask = 0x7;
#endif
        unsigned long prev = 0;
        for (int depth = 0; depth < 16 && fp != 0; ++depth) {
            if ((fp & kFpAlignMask) != 0 || fp <= prev) break;   // misaligned or not ascending
            auto* frame = reinterpret_cast<unsigned long*>(fp);
#if defined(__aarch64__)
            unsigned long ret = frame[1];
            unsigned long next = frame[0];
#else
            unsigned long ret = frame[-1];
            unsigned long next = frame[-2];
#endif
            if (ret == 0) break;
            char label[16];
            snprintf(label, sizeof(label), "  #%02d", depth);
            crash_probe_log_addr(label, ret);
            prev = fp;
            fp = next;
        }
    }
    crash_probe_got_rescan();
    if (sig > 0 && sig < NSIG) {
        sigaction(sig, &g_prev_sa[sig], nullptr);

        // Hand the fault back to whoever had the handler before us -- on this
        // device that is OH DFX, which writes the only symbolized 32+ frame
        // stack available (/data/log/faultlog/temp/cppcrash-<pid>-*, see
        // tool/debug.md section 7).  Restoring the disposition alone is not
        // enough: returning from a synchronously-raised fatal signal does not
        // re-deliver it, so DFX never saw a single one of our crashes -- 40
        // reports on the device and not one belongs to this app.  This probe
        // is meant to add pc/lr context, not to replace the platform dumper.
        //
        // Dump requests (SIGDUMP) are excluded: those are not faults, the
        // handler above already reports them as non-fatal, and re-raising
        // would turn a diagnostic request into a kill.
        //
        // 2026-11-10: hand over the ORIGINAL siginfo/ucontext instead of
        // raise(): a raised signal reaches the next handler as SI_TKILL with
        // pc inside raise(), so debuggerd's crash_dump64 would report the
        // probe, not the fault.  SIG_DFL/SIG_IGN: the disposition is already
        // restored, and returning re-executes the faulting instruction under it.
        if (!isDumpReq) {
            const struct sigaction& prev = g_prev_sa[sig];
            if ((prev.sa_flags & SA_SIGINFO) != 0 && prev.sa_sigaction != nullptr) {
                prev.sa_sigaction(sig, info, uctx);
            } else if (prev.sa_handler != SIG_DFL && prev.sa_handler != SIG_IGN &&
                       prev.sa_handler != nullptr) {
                prev.sa_handler(sig);
            }
        }
    }
}

// ---- stdout/stderr -> hilog ------------------------------------------------
//
// Bionic's fatal paths (__android_log_assert, __stack_chk_fail, fortify
// failures) do not go through liblog at all: async_safe_write_log
// (bionic/libc/async_safe/async_safe_log.cpp:518) opens /dev/socket/logdw,
// which does not exist on OH, and falls back to write_stderr.  Nothing reads
// fd 2 in this process, so every one of those messages is produced and then
// discarded -- which is why the observed aborts carried no explanation at all.
//
// The same black hole swallows Java System.err and any native fprintf(stderr).
// Rather than patch libc, fd 1 and 2 are redirected into a pipe that a reader
// thread forwards to hilog line by line.  One change recovers all of them, and
// it lives entirely on our side of the boundary.
//
// R-ADP-069: the pump must not block inside libc's read().  It is the one
// thread of the process that sits in read() for the process's whole life, so
// its return address is always libc read+8 (the instruction after `svc #0`).
// App protectors and packers inline-hook libc read() at startup by writing a
// 16-byte trampoline (ldr x17,#8; br x17; .quad target) over the stub; when
// the pump's read() returns it resumes at read+8, which is now the address
// literal, not code.  Device evidence: welab.bank (integration-53e9d477,
// m08-d01) SIGSEGV data abort at libc read+8 (on disk a `cmn`, no memory
// access); bybit, iamsmart, chinarailway, jccloudprinter and zhongan.ibank
// (9de98d7d / r3a) SIGILL ILL_ILLOPC at libc read+8.  Stock Android has no
// such thread (stdout/stderr go to /dev/null), so the race is ours.  The
// syscall is therefore issued from this library's own text, which nobody
// patches; the return address is inside StdioPumpSyscallRead.
//
// Returns the raw kernel result: bytes read, or -errno.
long StdioPumpSyscallRead(int fd, void* buf, size_t count)
{
#if defined(__aarch64__) && defined(__linux__)
    register long x0 __asm__("x0") = fd;
    register long x1 __asm__("x1") = reinterpret_cast<long>(buf);
    register long x2 __asm__("x2") = static_cast<long>(count);
    register long x8 __asm__("x8") = __NR_read;
    __asm__ volatile("svc #0" : "+r"(x0) : "r"(x1), "r"(x2), "r"(x8) : "memory", "cc");
    return x0;
#elif defined(__arm__) && defined(__linux__)
    // r7 holds the syscall number; it is also the Thumb frame pointer, so it
    // is saved and restored around the svc instead of bound as an operand.
    register long r0 __asm__("r0") = fd;
    register long r1 __asm__("r1") = reinterpret_cast<long>(buf);
    register long r2 __asm__("r2") = static_cast<long>(count);
    __asm__ volatile("push {r7}\n\tmov r7, %[nr]\n\tsvc #0\n\tpop {r7}"
                     : "+r"(r0) : "r"(r1), "r"(r2), [nr] "i"(__NR_read) : "memory", "cc");
    return r0;
#else
    ssize_t n = read(fd, buf, count);   // not a device target: no protector to race
    return n < 0 ? -static_cast<long>(errno) : static_cast<long>(n);
#endif
}

// read() semantics on top of StdioPumpSyscallRead: -1 with errno on failure.
ssize_t StdioPumpRead(int fd, void* buf, size_t count)
{
    long r = StdioPumpSyscallRead(fd, buf, count);
    if (r < 0 && r > -4096) {
        errno = static_cast<int>(-r);
        return -1;
    }
    return static_cast<ssize_t>(r);
}

void* StdioPumpThread(void* arg)
{
    int fd = static_cast<int>(reinterpret_cast<intptr_t>(arg));
    prctl(PR_SET_NAME, "oh-stdio-pump", 0, 0, 0);

    char buf[1024];
    size_t used = 0;
    while (true) {
        ssize_t n = StdioPumpRead(fd, buf + used, sizeof(buf) - used - 1);
        if (n <= 0) {
            if (n < 0 && errno == EINTR) continue;
            break;
        }
        used += static_cast<size_t>(n);
        buf[used] = '\0';

        // Emit whole lines; keep any partial tail for the next read.
        char* start = buf;
        while (char* nl = static_cast<char*>(memchr(start, '\n', used - (start - buf)))) {
            *nl = '\0';
            if (nl != start && OhAdapterLogOn(OH_ADAPTER_DOMAIN_NATIVE, LOG_INFO, "OH_Stdio")) {
                HiLogPrint(LOG_CORE, LOG_INFO, OH_ADAPTER_DOMAIN_NATIVE, "OH_Stdio",
                           "%{public}s", start);
            }
            start = nl + 1;
        }
        size_t remain = used - (start - buf);
        if (remain > 0 && start != buf) memmove(buf, start, remain);
        used = remain;
        if (used >= sizeof(buf) - 1) {   // no newline in a full buffer: flush it
            buf[used] = '\0';
            if (OhAdapterLogOn(OH_ADAPTER_DOMAIN_NATIVE, LOG_INFO, "OH_Stdio")) {
                HiLogPrint(LOG_CORE, LOG_INFO, OH_ADAPTER_DOMAIN_NATIVE, "OH_Stdio",
                           "%{public}s", buf);
            }
            used = 0;
        }
    }
    return nullptr;
}

void install_stdio_to_hilog()
{
    int pipeFds[2];
    if (pipe(pipeFds) != 0) {
        LOGI("stdio->hilog: pipe() failed, stderr stays unreadable");
        return;
    }
    // Line-buffer stdout so partial lines do not sit in libc buffers forever.
    setvbuf(stdout, nullptr, _IOLBF, 0);
    setvbuf(stderr, nullptr, _IONBF, 0);

    dup2(pipeFds[1], STDOUT_FILENO);
    dup2(pipeFds[1], STDERR_FILENO);
    close(pipeFds[1]);

    pthread_t t;
    if (pthread_create(&t, nullptr, StdioPumpThread,
                       reinterpret_cast<void*>(static_cast<intptr_t>(pipeFds[0]))) != 0) {
        LOGI("stdio->hilog: pthread_create failed");
        return;
    }
    pthread_detach(t);
    LOGI("stdio->hilog installed (recovers async_safe_fatal / assert / System.err)");

    // [dispatcher probe] Deliberately paired with the LOGI above, which goes
    // out through HiLogPrint directly.  This one goes through liblog's
    // dispatcher (__android_log_print -> __android_log_write_log_message ->
    // the logger oh_hilog_transport.cpp installs).  This function runs in the
    // fork child, so the pair answers one question the log alone cannot:
    //   both lines present -> the dispatcher works here, and the absence of
    //                         AOSP-tagged logs has some other cause;
    //   only the LOGI      -> the dispatcher is not effective in a fork child,
    //                         which is what direction 1 recorded and worked
    //                         around instead of fixing.
    // Without the pair, "no output" cannot be told apart from "never ran" --
    // the exact mistake that cost a round here.
    if (oh_adapter_probe_on != nullptr && oh_adapter_probe_on()) {
        __android_log_print(ANDROID_LOG_DEBUG, "OH_Probe",
                            "[OhDispatchProbe] liblog dispatcher reached in the fork child");
    }
}

// An uncaught C++ exception reaches abort() through std::terminate, and by that
// point the throw site is gone: the observed crash carried no log line at all
// and both pc and lr sat inside libc's abort, so the fault address said nothing
// about the cause.  This handler runs while the exception is still current, so
// it can name the type and the thread before letting the previous handler take
// over -- it diagnoses, it does not swallow.
std::terminate_handler g_prev_terminate = nullptr;

void terminate_probe_handler() {
    char threadName[32] = {0};
    prctl(PR_GET_NAME, threadName, 0, 0, 0);

    const char* typeName = "(none - terminate without an active exception)";
    if (std::type_info* t = abi::__cxa_current_exception_type()) {
        typeName = t->name();
    }
    HiLogPrint(LOG_CORE, LOG_ERROR, 0xD000F00u, "OH_CrashProbe",
               "std::terminate on thread '%{public}s' (tid=%{public}d): uncaught exception type=%{public}s",
               threadName, static_cast<int>(gettid()), typeName);

    // No try/catch to recover what(): this TU is built with -fno-exceptions,
    // so the handler cannot rethrow.  The mangled type name plus the thread
    // name is enough to identify the throw site, and demangling can be done
    // off-device with llvm-cxxfilt.

    if (g_prev_terminate != nullptr) g_prev_terminate();
    _exit(134);   // 128 + SIGABRT, in case the previous handler returns
}

void install_terminate_probe() {
    g_prev_terminate = std::set_terminate(terminate_probe_handler);
}

void install_crash_probe() {
    // Signal handling RETIRED 2026-08-07.  This used to sigaction() SIGSEGV /
    // SIGBUS / SIGILL / SIGABRT / SIGFPE plus the termination and RT signals,
    // and it was a net loss:
    //
    //   * it printed pc/lr only -- two frames, both inside libc for any abort()
    //     -- while OH DFX writes a 32+ frame symbolized stack with the full
    //     maps snapshot to /data/log/faultlog/temp/cppcrash-<pid>-* (the only
    //     place that stack exists; tool/debug.md section 7);
    //   * the handler returned without re-delivering, so DFX never saw a single
    //     crash from this process -- 40 reports on the device, none of them
    //     ours.  Every no-message abort chased through hilog this session was
    //     answerable from a faultlog that our own probe suppressed;
    //   * hooking 34..42 swallowed SIGDUMP (35), which is how DFX asks a
    //     process to self-dump -- that is why dumpcatcher/hidumper came back
    //     empty for our app (tool/debug.md 7.1c listed this as an unexcluded
    //     possibility; it is now confirmed).
    //
    // The stdio bridge below stays: it only redirects fd 1/2 into hilog and
    // changes no fault behaviour, and it is what makes async_safe_fatal
    // messages (which target a /dev/socket/logdw that does not exist here)
    // visible at all.
#if OH_CRASH_PROBE_DIAG
    // Restored as a SWITCHABLE diagnostic (2026-11-10).  The premise above --
    // "fault signals are left to OH DFX" -- did not hold for the Bionic child on
    // DAYU600: a fatal signal left no faultlog and no tombstone (HelloWorld,
    // ART in-process dumper re-entered and _exit(1)'d).  Unlike the retired
    // version this one chains to the previous handler with the original context
    // and does not hook SIGDUMP or the RT signals.
    {
        static const int kFaultSignals[] = {SIGSEGV, SIGBUS, SIGILL, SIGFPE, SIGABRT};
        struct sigaction sa;
        memset(&sa, 0, sizeof(sa));
        sa.sa_sigaction = crash_probe_handler;
        sa.sa_flags = SA_SIGINFO | SA_ONSTACK;
        sigemptyset(&sa.sa_mask);
        for (int s : kFaultSignals) {
            if (sigaction(s, &sa, &g_prev_sa[s]) != 0) {
                LOGE("crash probe: sigaction(%d) failed", s);
            }
        }
        LOGI("crash probe installed (OH_CRASH_PROBE_DIAG=1)");
    }
#endif
    install_stdio_to_hilog();

    LOGI("stdio->hilog installed; fault signals left to OH DFX "
         "(faultlog: /data/log/faultlog/temp/cppcrash-<pid>-*)");
}

jboolean nativeInitialize_impl(JNIEnv* env, jclass) {
    LOGI("nativeInitialize()");

    jboolean result = JNI_FALSE;
    std::call_once(g_initFlag, [&]() {
        install_crash_probe();
        AdapterBridge& bridge = AdapterBridge::getInstance();
        if (!bridge.initialize(env)) {
            LOGE("AdapterBridge initialization failed");
            return;
        }

        // Explicit RegisterNatives for AppSchedulerBridge / PackageManagerAdapter
        // (auto-dlsym never resolves their long-name exports in this library).
        adapter_bridge_register_adapter_natives(env);

        // Initialize OH IPC framework — SetCallingIdentity takes std::string&
        // (non-const ref) in V7, so we can't pass a string literal directly.
        std::string emptyId;
        OHOS::IPCSkeleton::SetCallingIdentity(emptyId);
        LOGI("OH IPC framework initialized");

#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_MMI)
        // Initialize input event bridge — fetch JavaVM from JNIEnv since `vm`
        // is only in scope inside JNI_OnLoad.
        JavaVM* jvm = nullptr;
        env->GetJavaVM(&jvm);
        OHInputBridge::getInstance().setJavaVM(jvm);
        LOGI("Input event bridge initialized");
#else
        LOGI("Input event bridge staged out (OH_BRIDGE_MOD_MMI off)");
#endif

#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_CES)
        // Initialize CommonEvent JNI callbacks
        if (!initCommonEventJNI(env)) {
            LOGE("CommonEvent JNI initialization failed (non-fatal)");
        }
#else
        LOGI("CommonEvent JNI staged out (OH_BRIDGE_MOD_CES off)");
#endif

        // Seed the Bionic resolver from OH's default-net DNS before the first
        // getaddrinfo / Cronet init.  OH's res_init leaves the per-netid nameserver
        // cache empty, so without this every hostname lookup fails (Cronet
        // ERR_NAME_NOT_RESOLVED -> "no network").  Resolved via dlsym so this links
        // even if the connectivity module is staged out of the bridge.
        if (auto syncDns = reinterpret_cast<void (*)()>(
                dlsym(RTLD_DEFAULT, "OH_SyncBionicDnsFromOH"))) {
            syncDns();
        } else {
            LOGI("nativeInitialize: OH_SyncBionicDnsFromOH not found (connectivity staged out?)");
        }

        g_initialized = true;
        result = JNI_TRUE;
    });

    if (g_initialized) result = JNI_TRUE;
    return result;
}

// G4 linkage self-check (2026-08-06): the child crashes calling
// RefBase::IncStrongRef through a GOT slot that reads 0 at runtime, yet the
// symbol is a GLOBAL undef and liboh_kit_utils.so exports it — a combination
// the loader should have made impossible.  External probing can't catch the
// process alive (it dies ~0.15s after spawn), so answer the three questions
// from inside, right before the crashing call chain:
//   1. does dlsym see the symbol in this namespace, and from which library?
//   2. which of our own PLT GOT slots are still 0 after load, by name?
//   3. which utils/ipc/bridge images are actually mapped, from which paths?
extern "C" ElfW(Dyn) _DYNAMIC[];

void g4_linkage_selfcheck() {
    void* sym = dlsym(RTLD_DEFAULT, "_ZN4OHOS7RefBase12IncStrongRefEPKv");
    LOGI("[G4chk] dlsym(RTLD_DEFAULT, IncStrongRef) = %{public}p", sym);
    if (sym != nullptr) {
        Dl_info di;
        if (dladdr(sym, &di) && di.dli_fname != nullptr) {
            LOGI("[G4chk] IncStrongRef provided by %{public}s (base=%{public}p)",
                 di.dli_fname, di.dli_fbase);
        }
    }

    Dl_info self;
    if (!dladdr(reinterpret_cast<void*>(&g4_linkage_selfcheck), &self) ||
        self.dli_fbase == nullptr) {
        LOGE("[G4chk] dladdr(self) failed, skipping GOT scan");
        return;
    }
    unsigned long base = reinterpret_cast<unsigned long>(self.dli_fbase);
    LOGI("[G4chk] bridge base=0x%{public}lx (%{public}s)", base,
         self.dli_fname ? self.dli_fname : "?");

    const PltRel* jmprel = nullptr;
    size_t pltrelsz = 0;
    long pltrelType = -1;
    const ElfW(Sym)* symtab = nullptr;
    const char* strtab = nullptr;
    for (const ElfW(Dyn)* d = _DYNAMIC; d->d_tag != DT_NULL; ++d) {
        unsigned long v = static_cast<unsigned long>(d->d_un.d_ptr);
        switch (d->d_tag) {
            case DT_JMPREL:
                jmprel = reinterpret_cast<const PltRel*>(v < base ? v + base : v);
                break;
            case DT_PLTRELSZ: pltrelsz = d->d_un.d_val; break;
            case DT_PLTREL: pltrelType = static_cast<long>(d->d_un.d_val); break;
            case DT_SYMTAB:
                symtab = reinterpret_cast<const ElfW(Sym)*>(v < base ? v + base : v);
                break;
            case DT_STRTAB:
                strtab = reinterpret_cast<const char*>(v < base ? v + base : v);
                break;
            default: break;
        }
    }
    if (jmprel == nullptr || symtab == nullptr || strtab == nullptr) {
        LOGE("[G4chk] dynamic section walk incomplete (jmprel=%{public}p symtab=%{public}p strtab=%{public}p)",
             jmprel, symtab, strtab);
        return;
    }
    if (pltrelType != static_cast<long>(kPltRelTag)) {
        LOGE("[G4chk] DT_PLTREL=%{public}ld, expected %{public}ld for this ABI - skipping GOT scan",
             pltrelType, static_cast<long>(kPltRelTag));
        return;
    }
    size_t total = pltrelsz / sizeof(PltRel);
    g_jmprel = jmprel;
    g_jmprel_count = total;
    g_symtab_cache = symtab;
    g_strtab_cache = strtab;
    g_bridge_base = base;
    size_t zeroed = 0;
    for (size_t i = 0; i < total; ++i) {
        unsigned symIdx = PLT_R_SYM(jmprel[i].r_info);
        const char* name = strtab + symtab[symIdx].st_name;
        const unsigned long* slot =
            reinterpret_cast<const unsigned long*>(base + jmprel[i].r_offset);
        if (*slot == 0) {
            ++zeroed;
            if (zeroed <= 12) {
                LOGE("[G4chk] ZERO GOT slot @0x%{public}lx (r_offset=0x%{public}lx) sym=%{public}s",
                     reinterpret_cast<unsigned long>(slot),
                     static_cast<unsigned long>(jmprel[i].r_offset), name);
            }
        }
    }
    LOGI("[G4chk] PLT reloc scan: %{public}zu slots total, %{public}zu still zero", total, zeroed);

    FILE* f = fopen("/proc/self/maps", "r");
    if (f != nullptr) {
        char line[512];
        while (fgets(line, sizeof(line), f) != nullptr) {
            if (strstr(line, "liboh_kit_utils") || strstr(line, "liboh_kit_ipc") ||
                strstr(line, "adapter_bridge")) {
                size_t n = strlen(line);
                if (n > 0 && line[n - 1] == '\n') line[n - 1] = '\0';
                LOGI("[G4chk] map %{public}s", line);
            }
        }
        fclose(f);
    }
}

jboolean nativeConnectToOHServices_impl(JNIEnv* env, jclass) {
    LOGI("nativeConnectToOHServices()");
    g4_linkage_selfcheck();
    {
        JavaVM* vm = nullptr;
        if (env != nullptr && env->GetJavaVM(&vm) == JNI_OK && vm != nullptr) {
            OHCallbackHandler::getInstance().setJavaVM(vm);
        } else {
            LOGE("nativeConnectToOHServices: GetJavaVM failed; bindService will not work");
        }
    }

#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_ABILITY)
    bool abilityMgrOk = OHAbilityManagerClient::getInstance().connect();
    bool appMgrOk = OHAppMgrClient::getInstance().connect();
    bool callbackOk = OHCallbackHandler::getInstance().registerCallbacks();
#else
    bool abilityMgrOk = false;
    bool appMgrOk = false;
    bool callbackOk = false;
    LOGE("AbilityMgr/AppMgr staged out (OH_BRIDGE_MOD_ABILITY off) — connect fails honestly");
#endif
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_WM)
    // SceneBoard (P1.3): there is no window service to connect to.  Each
    // ability's main-session ISession arrives with its AMS SessionInfo
    // (OhSessionRegistry) and is connected per window; windowMgrOk only says
    // the WM module is compiled in.
    (void)OhSceneSessionClient::getInstance();
    bool windowMgrOk = true;
    LOGI("WindowMgr: SceneBoard client, no service connection needed (ISession per ability via AMS SessionInfo)");
#else
    bool windowMgrOk = false;
    LOGE("WindowMgr staged out (OH_BRIDGE_MOD_WM off) — connect fails honestly");
#endif

    LOGI("Service connections: AbilityMgr=%{public}d, AppMgr=%{public}d, WindowMgr=%{public}d, Callbacks=%{public}d",
         abilityMgrOk, appMgrOk, windowMgrOk, callbackOk);

    return (jboolean)(abilityMgrOk && appMgrOk);
}

jboolean nativeAttachApplication_impl(JNIEnv* env, jclass, jobject thread,
                                      jint pid, jint uid, jstring packageName) {
    const char* pkgName = env->GetStringUTFChars(packageName, nullptr);
    LOGI("nativeAttachApplication: pid=%{public}d, uid=%{public}d, pkg=%{public}s, thread=%{public}p",
         pid, uid, pkgName, thread);

#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_ABILITY)
    JavaVM* jvm = nullptr;
    env->GetJavaVM(&jvm);
    bool result = OHAppMgrClient::getInstance().attachApplication(
            jvm, thread, pid, uid, pkgName);
#else
    bool result = false;
    LOGE("nativeAttachApplication staged out (OH_BRIDGE_MOD_ABILITY off) — returning false");
#endif

    env->ReleaseStringUTFChars(packageName, pkgName);
    return (jboolean)result;
}

void nativeNotifyAppState_impl(JNIEnv*, jclass, jint state) {
    LOGI("nativeNotifyAppState: state=%{public}d", state);
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_ABILITY)
    OHAppMgrClient::getInstance().notifyAppState(state);
#else
    LOGE("nativeNotifyAppState staged out (OH_BRIDGE_MOD_ABILITY off) — dropped");
#endif
}

void nativeShutdown_impl(JNIEnv*, jclass) {
    LOGI("nativeShutdown()");
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_ABILITY)
    OHCallbackHandler::getInstance().unregisterCallbacks();
#endif
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_WM)
    // Window sessions follow their Activities (disconnect on destroy); what is
    // left goes with the process.
    LOGI("nativeShutdown: SceneBoard window sessions are released with their Activities / the process");
#endif
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_ABILITY)
    OHAbilityManagerClient::getInstance().disconnect();
    OHAppMgrClient::getInstance().disconnect();
#endif
    AdapterBridge::getInstance().shutdown();
}

// Adapter log switch (debug_bridge_design_v2.html section 3.6): the threshold
// for the JAVA item, resolved by oh_adapter_log_gate.cpp from the hilog level
// parameters.  adapter.core.AdapterLog polls this at most once per second.
extern "C" int OhAdapterLogThreshold(uint32_t domain, const char* tag);

jint nativeAdapterLogThreshold_impl(JNIEnv*, jclass, jint domain) {
    return (jint)OhAdapterLogThreshold((uint32_t)domain, nullptr);
}

jboolean nativeIsOHEnvironment_impl(JNIEnv*, jclass) {
    return (jboolean)g_initialized;
}

const JNINativeMethod kMethods[] = {
    {"nativeInitialize",          "()Z",  (void*)nativeInitialize_impl},
    {"nativeConnectToOHServices", "()Z",  (void*)nativeConnectToOHServices_impl},
    {"nativeAttachApplication",
        "(Ljava/lang/Object;IILjava/lang/String;)Z",
        (void*)nativeAttachApplication_impl},
    {"nativeNotifyAppState",      "(I)V", (void*)nativeNotifyAppState_impl},
    {"nativeShutdown",            "()V",  (void*)nativeShutdown_impl},
    {"nativeIsOHEnvironment",     "()Z",  (void*)nativeIsOHEnvironment_impl},
    {"nativeAdapterLogThreshold", "(I)I", (void*)nativeAdapterLogThreshold_impl},
};

}  // namespace

int register_OHEnvironment(JNIEnv* env) {
    jclass clazz = env->FindClass("adapter/core/OHEnvironment");
    if (!clazz) {
        if (env->ExceptionCheck()) env->ExceptionClear();
        LOGE("register_OHEnvironment: FindClass(adapter/core/OHEnvironment) null");
        return JNI_ERR;
    }
    jint rc = env->RegisterNatives(clazz, kMethods,
                                   sizeof(kMethods) / sizeof(kMethods[0]));
    env->DeleteLocalRef(clazz);
    if (rc != JNI_OK) {
        if (env->ExceptionCheck()) {
            env->ExceptionDescribe();
            env->ExceptionClear();
        }
        LOGE("register_OHEnvironment: RegisterNatives failed rc=%{public}d", (int)rc);
    } else {
        LOGI("register_OHEnvironment: OK 6 methods");
    }
    return rc;
}
