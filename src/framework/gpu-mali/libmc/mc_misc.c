// ============================================================================
// mc_misc.c -- the remaining hand-written translations (arm64).
// Design: doc/design/compat/aosp_egl_compat_oh_gpu_design_v3.html ch8
//
//   __assert_fail          argument ORDER differs from Bionic's __assert2
//   sysconf / pathconf     the _SC_* / _PC_* constants are pure convention and
//                          the two libcs picked different numbers
//   atexit                 Bionic does not export atexit (it lives in each
//                          DSO's crtbegin); musl's is __cxa_atexit(fn, 0, dso)
//   DFX_SetCrashObj        musl libc's own definition (see below)
//   newlocale              musl's LC_ALL_MASK has bits Bionic rejects
//   sendmsg / recvmsg      musl's LP64 msghdr/cmsghdr use int + pad where the
//                          kernel reads size_t
//   __fd_chk               OH musl fortify entry with no Bionic counterpart
//
// The arm32 translations getpwnam/getpwuid (LP32 struct passwd) and the
// *_time64 family are gone: the DAYU600 island does not import them, and on
// arm64 time_t/off_t are 64 bit on both sides.  Old version: bkup/ab_20261105_g1.
// ============================================================================
#include "mc_musl_abi.h"

#include <sys/select.h>   // fd_set for the __fd_chk translation

// ---------------------------------------------------------------------------
// fortify: FD_SET / FD_CLR bound check
//   OH musl: void __fd_chk(int fd)            src/fortify/linux/fortify.c
//            fd < 0 or fd >= FD_SETSIZE -> __fortify_error
//   Bionic : int __FD_ISSET_chk(int fd, const fd_set* set, size_t set_size)
//            bionic/fortify.cpp runs the same two fd checks (plus a size check
//            that a full fd_set always passes) and fails through Bionic's own
//            __fortify_fatal.  Calling it with a real fd_set reproduces musl's
//            check exactly; the bit it reads is discarded.
//   Importer: libmodem_halo.z.so, a runtime-dlopen island member (2026-11-10).
// ---------------------------------------------------------------------------
__attribute__((visibility("default")))
void __fd_chk(int fd)
{
    static const fd_set mc_fd_chk_set;   // zeroed; only its size matters
    (void)MC_CALL(__FD_ISSET_chk, int (*)(int, const fd_set *, size_t))
        (fd, &mc_fd_chk_set, sizeof(mc_fd_chk_set));
}

// ---------------------------------------------------------------------------
// assert
//   musl   : __assert_fail(expr, file, line, func)   include/assert.h
//   Bionic : __assert2(file, line, function, msg)    include/assert.h
//   Same four values, rotated.  Both are noreturn.
// ---------------------------------------------------------------------------
__attribute__((visibility("default"), noreturn))
void __assert_fail(const char *expr, const char *file, int line, const char *func)
{
    MC_CALL(__assert2, void (*)(const char *, int, const char *, const char *))
        (file, line, func, expr);
    __builtin_unreachable();
}

// ---------------------------------------------------------------------------
// sysconf
//
// POSIX fixes the _SC_* NAMES, never their values, and the two libcs chose
// disjoint numberings (musl include/unistd.h:346.., Bionic bits/sysconf.h:37..)
// -- musl's _SC_PAGESIZE is 30, Bionic's is 0x27.  Forwarding the raw integer
// would silently answer a different question, which is the worst possible
// failure mode: a plausible number for the wrong query.
//
// The table below is indexed by the MUSL constant and stores the BIONIC one
// biased by +1, so that a zero entry means "no mapping" and does not collide
// with Bionic's _SC_ARG_MAX == 0.  Only the musl indices are written out by
// hand; every right-hand side is a Bionic macro, so the compiler checks it.
//
// The queries Bionic does not implement return -1/EINVAL.  That is sysconf's
// specified answer for a name the implementation does not recognise -- it is
// not a placeholder value, and no caller can mistake it for one.
// ---------------------------------------------------------------------------
#define MC_SC_MAX 251
#define MC_M(bionic) ((short)((bionic) + 1))

static const short mc_sysconf_map[MC_SC_MAX] = {
    [0]   = MC_M(_SC_ARG_MAX),
    [1]   = MC_M(_SC_CHILD_MAX),
    [2]   = MC_M(_SC_CLK_TCK),
    [3]   = MC_M(_SC_NGROUPS_MAX),
    [4]   = MC_M(_SC_OPEN_MAX),
    [5]   = MC_M(_SC_STREAM_MAX),
    [6]   = MC_M(_SC_TZNAME_MAX),
    [7]   = MC_M(_SC_JOB_CONTROL),
    [8]   = MC_M(_SC_SAVED_IDS),
    [9]   = MC_M(_SC_REALTIME_SIGNALS),
    [10]  = MC_M(_SC_PRIORITY_SCHEDULING),
    [11]  = MC_M(_SC_TIMERS),
    [12]  = MC_M(_SC_ASYNCHRONOUS_IO),
    [13]  = MC_M(_SC_PRIORITIZED_IO),
    [14]  = MC_M(_SC_SYNCHRONIZED_IO),
    [15]  = MC_M(_SC_FSYNC),
    [16]  = MC_M(_SC_MAPPED_FILES),
    [17]  = MC_M(_SC_MEMLOCK),
    [18]  = MC_M(_SC_MEMLOCK_RANGE),
    [19]  = MC_M(_SC_MEMORY_PROTECTION),
    [20]  = MC_M(_SC_MESSAGE_PASSING),
    [21]  = MC_M(_SC_SEMAPHORES),
    [22]  = MC_M(_SC_SHARED_MEMORY_OBJECTS),
    [23]  = MC_M(_SC_AIO_LISTIO_MAX),
    [24]  = MC_M(_SC_AIO_MAX),
    [25]  = MC_M(_SC_AIO_PRIO_DELTA_MAX),
    [26]  = MC_M(_SC_DELAYTIMER_MAX),
    [27]  = MC_M(_SC_MQ_OPEN_MAX),
    [28]  = MC_M(_SC_MQ_PRIO_MAX),
    [29]  = MC_M(_SC_VERSION),
    [30]  = MC_M(_SC_PAGESIZE),          // musl _SC_PAGE_SIZE == _SC_PAGESIZE == 30
    [31]  = MC_M(_SC_RTSIG_MAX),
    [32]  = MC_M(_SC_SEM_NSEMS_MAX),
    [33]  = MC_M(_SC_SEM_VALUE_MAX),
    [34]  = MC_M(_SC_SIGQUEUE_MAX),
    [35]  = MC_M(_SC_TIMER_MAX),
    [36]  = MC_M(_SC_BC_BASE_MAX),
    [37]  = MC_M(_SC_BC_DIM_MAX),
    [38]  = MC_M(_SC_BC_SCALE_MAX),
    [39]  = MC_M(_SC_BC_STRING_MAX),
    [40]  = MC_M(_SC_COLL_WEIGHTS_MAX),
    [42]  = MC_M(_SC_EXPR_NEST_MAX),
    [43]  = MC_M(_SC_LINE_MAX),
    [44]  = MC_M(_SC_RE_DUP_MAX),
    [46]  = MC_M(_SC_2_VERSION),
    [47]  = MC_M(_SC_2_C_BIND),
    [48]  = MC_M(_SC_2_C_DEV),
    [49]  = MC_M(_SC_2_FORT_DEV),
    [50]  = MC_M(_SC_2_FORT_RUN),
    [51]  = MC_M(_SC_2_SW_DEV),
    [52]  = MC_M(_SC_2_LOCALEDEF),
    [60]  = MC_M(_SC_IOV_MAX),           // musl _SC_UIO_MAXIOV == _SC_IOV_MAX == 60
    [67]  = MC_M(_SC_THREADS),
    [68]  = MC_M(_SC_THREAD_SAFE_FUNCTIONS),
    [69]  = MC_M(_SC_GETGR_R_SIZE_MAX),
    [70]  = MC_M(_SC_GETPW_R_SIZE_MAX),
    [71]  = MC_M(_SC_LOGIN_NAME_MAX),
    [72]  = MC_M(_SC_TTY_NAME_MAX),
    [73]  = MC_M(_SC_THREAD_DESTRUCTOR_ITERATIONS),
    [74]  = MC_M(_SC_THREAD_KEYS_MAX),
    [75]  = MC_M(_SC_THREAD_STACK_MIN),
    [76]  = MC_M(_SC_THREAD_THREADS_MAX),
    [77]  = MC_M(_SC_THREAD_ATTR_STACKADDR),
    [78]  = MC_M(_SC_THREAD_ATTR_STACKSIZE),
    [79]  = MC_M(_SC_THREAD_PRIORITY_SCHEDULING),
    [80]  = MC_M(_SC_THREAD_PRIO_INHERIT),
    [81]  = MC_M(_SC_THREAD_PRIO_PROTECT),
    [82]  = MC_M(_SC_THREAD_PROCESS_SHARED),
    [83]  = MC_M(_SC_NPROCESSORS_CONF),
    [84]  = MC_M(_SC_NPROCESSORS_ONLN),
    [85]  = MC_M(_SC_PHYS_PAGES),
    [86]  = MC_M(_SC_AVPHYS_PAGES),
    [87]  = MC_M(_SC_ATEXIT_MAX),
    [88]  = MC_M(_SC_PASS_MAX),
    [89]  = MC_M(_SC_XOPEN_VERSION),
    [90]  = MC_M(_SC_XOPEN_XCU_VERSION),
    [91]  = MC_M(_SC_XOPEN_UNIX),
    [92]  = MC_M(_SC_XOPEN_CRYPT),
    [93]  = MC_M(_SC_XOPEN_ENH_I18N),
    [94]  = MC_M(_SC_XOPEN_SHM),
    [95]  = MC_M(_SC_2_CHAR_TERM),
    [97]  = MC_M(_SC_2_UPE),
    // 98..100 (_SC_XOPEN_XPG2/3/4) and 109 (_SC_NZERO): no Bionic counterpart.
    [125] = MC_M(_SC_XBS5_ILP32_OFF32),
    [126] = MC_M(_SC_XBS5_ILP32_OFFBIG),
    [127] = MC_M(_SC_XBS5_LP64_OFF64),
    [128] = MC_M(_SC_XBS5_LPBIG_OFFBIG),
    [129] = MC_M(_SC_XOPEN_LEGACY),
    [130] = MC_M(_SC_XOPEN_REALTIME),
    [131] = MC_M(_SC_XOPEN_REALTIME_THREADS),
    [132] = MC_M(_SC_ADVISORY_INFO),
    [133] = MC_M(_SC_BARRIERS),
    [137] = MC_M(_SC_CLOCK_SELECTION),
    [138] = MC_M(_SC_CPUTIME),
    [139] = MC_M(_SC_THREAD_CPUTIME),
    [149] = MC_M(_SC_MONOTONIC_CLOCK),
    [153] = MC_M(_SC_READER_WRITER_LOCKS),
    [154] = MC_M(_SC_SPIN_LOCKS),
    [155] = MC_M(_SC_REGEXP),
    [157] = MC_M(_SC_SHELL),
    [159] = MC_M(_SC_SPAWN),
    [160] = MC_M(_SC_SPORADIC_SERVER),
    [161] = MC_M(_SC_THREAD_SPORADIC_SERVER),
    [164] = MC_M(_SC_TIMEOUTS),
    [165] = MC_M(_SC_TYPED_MEMORY_OBJECTS),
    [168] = MC_M(_SC_2_PBS),
    [169] = MC_M(_SC_2_PBS_ACCOUNTING),
    [170] = MC_M(_SC_2_PBS_LOCATE),
    [171] = MC_M(_SC_2_PBS_MESSAGE),
    [172] = MC_M(_SC_2_PBS_TRACK),
    [173] = MC_M(_SC_SYMLOOP_MAX),
    // 174 (_SC_STREAMS): no Bionic counterpart.
    [175] = MC_M(_SC_2_PBS_CHECKPOINT),
    // The V6_* forms ask the same four questions as the V7_* forms (POSIX.1-2001
    // vs .1-2008 spelling of the programming-environment query); Bionic only
    // defines the V7 names, and answers them identically for both editions.
    [176] = MC_M(_SC_V7_ILP32_OFF32),
    [177] = MC_M(_SC_V7_ILP32_OFFBIG),
    [178] = MC_M(_SC_V7_LP64_OFF64),
    [179] = MC_M(_SC_V7_LPBIG_OFFBIG),
    [180] = MC_M(_SC_HOST_NAME_MAX),
    [181] = MC_M(_SC_TRACE),
    [182] = MC_M(_SC_TRACE_EVENT_FILTER),
    [183] = MC_M(_SC_TRACE_INHERIT),
    [184] = MC_M(_SC_TRACE_LOG),
    [235] = MC_M(_SC_IPV6),
    [236] = MC_M(_SC_RAW_SOCKETS),
    [237] = MC_M(_SC_V7_ILP32_OFF32),
    [238] = MC_M(_SC_V7_ILP32_OFFBIG),
    [239] = MC_M(_SC_V7_LP64_OFF64),
    [240] = MC_M(_SC_V7_LPBIG_OFFBIG),
    [241] = MC_M(_SC_SS_REPL_MAX),
    [242] = MC_M(_SC_TRACE_EVENT_NAME_MAX),
    [243] = MC_M(_SC_TRACE_NAME_MAX),
    [244] = MC_M(_SC_TRACE_SYS_MAX),
    [245] = MC_M(_SC_TRACE_USER_EVENT_MAX),
    [246] = MC_M(_SC_XOPEN_STREAMS),
    [247] = MC_M(_SC_THREAD_ROBUST_PRIO_INHERIT),
    [248] = MC_M(_SC_THREAD_ROBUST_PRIO_PROTECT),
    // 249/250 (_SC_MINSIGSTKSZ/_SC_SIGSTKSZ): no Bionic counterpart.
};

__attribute__((visibility("default")))
long sysconf(int name)
{
    if (name < 0 || name >= MC_SC_MAX || mc_sysconf_map[name] == 0) {
        return mc_fail(EINVAL);
    }
    return MC_CALL(sysconf, long (*)(int))(mc_sysconf_map[name] - 1);
}

// ---------------------------------------------------------------------------
// pathconf
//   Same story, smaller table: musl include/unistd.h:324-344 numbers
//   _PC_LINK_MAX 0, Bionic include/unistd.h:55-74 numbers it 1 and puts
//   _PC_FILESIZEBITS at 0.
// ---------------------------------------------------------------------------
#define MC_PC_MAX 21

static const short mc_pathconf_map[MC_PC_MAX] = {
    [0]  = MC_M(_PC_LINK_MAX),
    [1]  = MC_M(_PC_MAX_CANON),
    [2]  = MC_M(_PC_MAX_INPUT),
    [3]  = MC_M(_PC_NAME_MAX),
    [4]  = MC_M(_PC_PATH_MAX),
    [5]  = MC_M(_PC_PIPE_BUF),
    [6]  = MC_M(_PC_CHOWN_RESTRICTED),
    [7]  = MC_M(_PC_NO_TRUNC),
    [8]  = MC_M(_PC_VDISABLE),
    [9]  = MC_M(_PC_SYNC_IO),
    [10] = MC_M(_PC_ASYNC_IO),
    [11] = MC_M(_PC_PRIO_IO),
    // 12 (_PC_SOCK_MAXBUF): Linux-specific, no Bionic counterpart.
    [13] = MC_M(_PC_FILESIZEBITS),
    [14] = MC_M(_PC_REC_INCR_XFER_SIZE),
    [15] = MC_M(_PC_REC_MAX_XFER_SIZE),
    [16] = MC_M(_PC_REC_MIN_XFER_SIZE),
    [17] = MC_M(_PC_REC_XFER_ALIGN),
    [18] = MC_M(_PC_ALLOC_SIZE_MIN),
    [19] = MC_M(_PC_SYMLINK_MAX),
    [20] = MC_M(_PC_2_SYMLINKS),
};

__attribute__((visibility("default")))
long pathconf(const char *path, int name)
{
    if (name < 0 || name >= MC_PC_MAX || mc_pathconf_map[name] == 0) {
        return mc_fail(EINVAL);
    }
    return MC_CALL(pathconf, long (*)(const char *, int))(path, mc_pathconf_map[name] - 1);
}

// ---------------------------------------------------------------------------
// atexit
//
// musl: atexit(f) == __cxa_atexit((void (*)(void *))f, 0, __dso_handle) with
// the handle of the libc.  Bionic exports no atexit symbol at all -- every DSO
// gets a private copy from crtbegin that passes its own __dso_handle.  libmc is
// "libc.so" for the island, so it registers with a handle of its own.  libmc is
// never unloaded, so __cxa_finalize(handle) never runs early: the handlers run
// at process exit, in reverse registration order, which is atexit's contract.
// ---------------------------------------------------------------------------
__attribute__((visibility("hidden"))) char mc_dso_handle;

__attribute__((visibility("default")))
int atexit(void (*fn)(void))
{
    return MC_CALL(__cxa_atexit, int (*)(void (*)(void *), void *, void *))
               ((void (*)(void *))fn, NULL, &mc_dso_handle);
}

// ---------------------------------------------------------------------------
// DFX_SetCrashObj
//
// This IS musl's definition.  In the OH musl libc.so the symbol is a weak alias
// of __DFX_SetCrashObj, which returns 0 and records nothing
// (src/dfx/dfx_signal_handler_stub.c); the real implementation is interposed
// by OH's faultloggerd signal-handler library when that library is loaded.
// The mali island has no faultloggerd -- crashes in this process go to Bionic's
// debuggerd -- so the libc-level behaviour the importers see on OH without the
// DFX library is the behaviour reproduced here.  Consequence (recorded in the
// design, risk R6): a crash context set by the importer (ubsan_minimal, OH
// libc++'s set_fatal_message failure path) does not appear in the tombstone.
// ---------------------------------------------------------------------------
__attribute__((visibility("default")))
uintptr_t DFX_SetCrashObj(uint8_t type, uintptr_t addr)
{
    (void)type;
    (void)addr;
    return 0;
}

// ---------------------------------------------------------------------------
// newlocale
//
// musl defines LC_ALL_MASK as 0x7fffffff; libc++ passes it for "all
// categories".  Bionic's newlocale returns EINVAL for any bit outside its own
// LC_ALL_MASK (bionic/libc/bionic/locale.cpp).  The category numbers 0..5 and
// the per-category masks (1 << LC_x) agree between the libcs, and musl assigns
// no meaning to the bits above its categories, so clearing them is exact.
// ---------------------------------------------------------------------------
__attribute__((visibility("default")))
locale_t newlocale(int mask, const char *name, locale_t base)
{
    return MC_CALL(newlocale, locale_t (*)(int, const char *, locale_t))
               (mask & LC_ALL_MASK, name, base);
}

// ---------------------------------------------------------------------------
// sendmsg / recvmsg   (transcriptions of musl src/network/sendmsg.c and
//                      recvmsg.c, LONG_MAX > INT_MAX branch)
//
// musl's msghdr carries msg_iovlen / msg_controllen as int + pad and its
// cmsghdr carries cmsg_len as socklen_t + pad; the kernel (and Bionic, which
// passes the header straight to it) reads size_t.  musl copies the header and
// zeroes the pads; sendmsg additionally copies the control buffer and zeroes
// every cmsg pad.  Same here.  On aarch64 SCM_TIMESTAMP == SCM_TIMESTAMP_OLD,
// so musl's __convert_scm_timestamps is a no-op and has no counterpart.
// ---------------------------------------------------------------------------
#define MC_SCM_MAX_FD 255
// musl: struct cmsghdr chbuf[CMSG_SPACE(255*sizeof(int))/sizeof(struct cmsghdr)+1]
#define MC_CHBUF_ENTRIES \
    ((((MC_SCM_MAX_FD * sizeof(int)) + 7) & ~(size_t)7) / sizeof(struct mc_musl_cmsghdr) + 1 + 1)

static void mc_msghdr_copy(struct mc_musl_msghdr *d, const struct mc_musl_msghdr *s)
{
    d->msg_name       = s->msg_name;
    d->msg_namelen    = s->msg_namelen;
    d->msg_iov        = s->msg_iov;
    d->msg_iovlen     = s->msg_iovlen;
    d->__pad1         = s->__pad1;
    d->msg_control    = s->msg_control;
    d->msg_controllen = s->msg_controllen;
    d->__pad2         = s->__pad2;
    d->msg_flags      = s->msg_flags;
}

__attribute__((visibility("default")))
ssize_t sendmsg(int fd, const struct msghdr *msg, int flags)
{
    struct mc_musl_msghdr h;
    struct mc_musl_cmsghdr chbuf[MC_CHBUF_ENTRIES], *c;
    const struct mc_musl_msghdr *m = (const struct mc_musl_msghdr *)msg;

    if (m) {
        mc_bzero(&h, sizeof(h));
        mc_msghdr_copy(&h, m);
        h.__pad1 = h.__pad2 = 0;
        if (h.msg_controllen) {
            if (h.msg_controllen > sizeof(chbuf)) {
                return mc_fail(ENOMEM);
            }
            mc_bcopy(chbuf, h.msg_control, h.msg_controllen);
            h.msg_control = chbuf;
            for (c = MC_CMSG_FIRSTHDR(&h); c; c = MC_CMSG_NXTHDR(&h, c)) {
                c->__pad1 = 0;
            }
        }
    }
    return MC_CALL(sendmsg, ssize_t (*)(int, const void *, int))(fd, m ? (const void *)&h : NULL, flags);
}

__attribute__((visibility("default")))
ssize_t recvmsg(int fd, struct msghdr *msg, int flags)
{
    struct mc_musl_msghdr h;
    struct mc_musl_msghdr *orig = (struct mc_musl_msghdr *)msg;

    if (orig) {
        mc_bzero(&h, sizeof(h));
        mc_msghdr_copy(&h, orig);
        h.__pad1 = h.__pad2 = 0;
    }
    ssize_t r = MC_CALL(recvmsg, ssize_t (*)(int, void *, int))(fd, orig ? (void *)&h : NULL, flags);
    // musl copies the header back unconditionally (msg_controllen and
    // msg_flags are kernel outputs); the pads come back zero, as in musl.
    if (orig) mc_msghdr_copy(orig, &h);
    return r;
}