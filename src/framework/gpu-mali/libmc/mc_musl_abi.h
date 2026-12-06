// ============================================================================
// mc_musl_abi.h -- the musl side of the libmc translation layer (arm64).
// Design: doc/design/compat/aosp_egl_compat_oh_gpu_design_v3.html ch8
//
// Two jobs:
//   1) Mirror, by hand, every musl-ABI object whose layout differs from the
//      Bionic object of the same name.  The Mali driver, its vendor libraries
//      and OH libc++ were compiled against OH musl (aarch64), so THEY own these
//      layouts; libmc must read and write exactly them.  Every mirror below is
//      derived from ~/oh/third_party/musl (arch/aarch64 + include, LP64
//      branches) and carries its offsets in a comment.
//   2) Give the hand-written translation TUs a typed way to reach Bionic.
//      libmc has ZERO DT_NEEDED, so it cannot *call* Bionic directly: every
//      backend address arrives through mc_slots[], filled by the EGL glue.
//      MC_CALL()/MC_OBJ() are the only sanctioned way to touch it.
//
// Bionic system headers ARE included here.  That is safe: a declaration emits
// no relocation.  What must never happen is a *call* to a Bionic function by
// its own name -- that would create an undefined symbol and force a DT_NEEDED.
//
// The _Static_assert block at the end turns every ABI claim this layer relies
// on into a build-time proof against the real Bionic headers.  On arm64 most
// objects are the kernel's own layout on both sides (off_t, time_t, struct
// stat, statfs, timespec, rusage prefix ...), which is why most of the surface
// is plain forwarding; the asserts are the licence for that forwarding.  The
// DAYU200 / arm32 version of this file is kept in bkup/ab_20261105_g1/ and in
// design v2.
// ============================================================================
#ifndef MC_MUSL_ABI_H
#define MC_MUSL_ABI_H

#define _GNU_SOURCE 1

#include <stddef.h>
#include <stdint.h>

// --- Bionic side (types only; never called by name) -------------------------
#include <dirent.h>
#include <errno.h>
#include <link.h>
#include <locale.h>
#include <malloc.h>
#include <poll.h>
#include <pthread.h>
#include <sched.h>
#include <semaphore.h>
#include <signal.h>
#include <sys/resource.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <sys/time.h>
#include <sys/utsname.h>
#include <sys/vfs.h>
#include <time.h>
#include <unistd.h>
#include <wchar.h>

#include "mc_slots.h"

#if !defined(__aarch64__) || !defined(__LP64__)
#error "libmc (DAYU600) is aarch64 LP64 only; the arm32 layer lives in bkup/ab_20261105_g1"
#endif

// ---------------------------------------------------------------------------
// Reaching the backend
// ---------------------------------------------------------------------------
// MC_CALL(target, fntype)(args...)  -- call Bionic's `target` through its slot
// MC_OBJ (target, objptrtype)       -- address of Bionic's data object `target`
#define MC_CALL(target, fntype) ((fntype)(mc_slots[MC_SLOT_##target]))
#define MC_OBJ(target, objptrtype) ((objptrtype)(mc_slots[MC_SLOT_##target]))

// errno: musl's __errno_location and Bionic's __errno both return int*, and
// libmc exports the former as a thunk onto the latter, so there is exactly one
// errno per thread in the process.
static inline int *mc_errno_ptr(void)
{
    return MC_CALL(__errno, int *(*)(void))();
}
static inline int mc_fail(int e)
{
    *mc_errno_ptr() = e;
    return -1;
}

// Freestanding byte helpers.  -ffreestanding keeps clang from synthesising
// memcpy/memset calls for these loops; libmc must not call its own thunks for
// internal bookkeeping.
static inline void mc_bzero(void *p, size_t n)
{
    volatile unsigned char *d = (volatile unsigned char *)p;
    while (n--) *d++ = 0;
}
static inline void mc_bcopy(void *dst, const void *src, size_t n)
{
    volatile unsigned char *d = (volatile unsigned char *)dst;
    const unsigned char *s = (const unsigned char *)src;
    while (n--) *d++ = *s++;
}

// ---------------------------------------------------------------------------
// musl signal objects
//   sigset_t = struct { unsigned long __bits[128/sizeof(long)] }  => 128 bytes
//   Only the first 8 bytes (64 Linux signals) carry information; the rest
//   exists so that a musl-compiled caller's object is the right size.
//   Bionic LP64: sigset64_t IS sigset_t, one unsigned long = 8 bytes.
//
//   struct sigaction (musl include/signal.h)
//     handler@0(8)  sa_mask@8(128)  sa_flags@136(4)  pad@140  sa_restorer@144
//                                                                  => 152 bytes
//   Bionic LP64 struct sigaction / sigaction64 (bits/signal_types.h):
//     sa_flags@0(4) pad@4  handler@8  sa_mask@16(8)  sa_restorer@24 => 32 bytes
//   Field ORDER differs, not just the mask width: translated field by field.
// ---------------------------------------------------------------------------
#define MC_MUSL_SIGSET_LONGS (128 / (int)sizeof(long))
struct mc_musl_sigset {
    unsigned long __bits[MC_MUSL_SIGSET_LONGS];
};

struct mc_musl_sigaction {
    void                  *sa_handler_;      // union of handler / sigaction
    struct mc_musl_sigset  sa_mask;
    int                    sa_flags;
    void                 (*sa_restorer)(void);
};

#define MC_SIGSET_KBYTES 8

static inline void mc_sigset_m2b(const struct mc_musl_sigset *m, sigset64_t *b)
{
    mc_bcopy(b, m, MC_SIGSET_KBYTES);
}

static inline void mc_sigset_b2m(const sigset64_t *b, struct mc_musl_sigset *m)
{
    mc_bzero(m, sizeof(*m));
    mc_bcopy(m, b, MC_SIGSET_KBYTES);
}

// ---------------------------------------------------------------------------
// musl struct statvfs   (musl include/sys/statvfs.h, LP64 little-endian)
//   f_bsize@0 f_frsize@8 f_blocks@16 f_bfree@24 f_bavail@32 f_files@40
//   f_ffree@48 f_favail@56 f_fsid@64 (zero-width pad) f_flag@72 f_namemax@80
//   f_type@88 __reserved[5]@92                                    => 112 bytes
//   Bionic LP64 struct statvfs has the same first 88 bytes but puts reserved
//   words where musl has f_type, so Bionic's statvfs would leave f_type zero.
//   musl builds statvfs out of statfs (src/stat/statvfs.c); libmc does the same.
// ---------------------------------------------------------------------------
struct mc_musl_statvfs {
    unsigned long f_bsize;
    unsigned long f_frsize;
    uint64_t      f_blocks;
    uint64_t      f_bfree;
    uint64_t      f_bavail;
    uint64_t      f_files;
    uint64_t      f_ffree;
    uint64_t      f_favail;
    unsigned long f_fsid;
    unsigned long f_flag;
    unsigned long f_namemax;
    unsigned int  f_type;
    int           __reserved[5];
};

// ---------------------------------------------------------------------------
// musl struct msghdr / cmsghdr   (musl include/sys/socket.h, LP64 LE)
//   msghdr: msg_name@0 msg_namelen@8 msg_iov@16 msg_iovlen@24(int) __pad1@28
//           msg_control@32 msg_controllen@40(socklen_t) __pad2@44 msg_flags@48
//                                                                  => 56 bytes
//   Bionic/kernel: msg_iovlen and msg_controllen are size_t (8 bytes at 24 and
//   40).  The kernel therefore reads musl's pads as the high halves -- musl's
//   own sendmsg/recvmsg copy the header and zero the pads first; so do we.
//   cmsghdr: cmsg_len@0(socklen_t) __pad1@4 cmsg_level@8 cmsg_type@12 => 16
//   (kernel cmsg_len is size_t: same pad story).
// ---------------------------------------------------------------------------
struct mc_musl_msghdr {
    void         *msg_name;
    socklen_t     msg_namelen;
    struct iovec *msg_iov;
    int           msg_iovlen;
    int           __pad1;
    void         *msg_control;
    socklen_t     msg_controllen;
    int           __pad2;
    int           msg_flags;
};

struct mc_musl_cmsghdr {
    socklen_t cmsg_len;
    int       __pad1;
    int       cmsg_level;
    int       cmsg_type;
};

// musl CMSG_* macros, transcribed onto the mirrors (include/sys/socket.h).
#define MC_CMSG_ALIGNL(len) (((len) + sizeof(long) - 1) & ~(long)(sizeof(long) - 1))
#define MC_CMSG_NEXT(c) ((unsigned char *)(c) + MC_CMSG_ALIGNL((c)->cmsg_len))
#define MC_MHDR_END(m) ((unsigned char *)(m)->msg_control + (m)->msg_controllen)
#define MC_CMSG_FIRSTHDR(m) \
    ((size_t)(m)->msg_controllen >= sizeof(struct mc_musl_cmsghdr) \
         ? (struct mc_musl_cmsghdr *)(m)->msg_control : (struct mc_musl_cmsghdr *)0)
#define MC_CMSG_NXTHDR(m, c) \
    ((c)->cmsg_len < sizeof(struct mc_musl_cmsghdr) || \
     MC_CMSG_NEXT(c) + sizeof(struct mc_musl_cmsghdr) >= MC_MHDR_END(m) \
         ? (struct mc_musl_cmsghdr *)0 : (struct mc_musl_cmsghdr *)MC_CMSG_NEXT(c))

// ---------------------------------------------------------------------------
// musl pthread attribute objects   (musl include/alltypes.h.in)
//   pthread_mutexattr_t = struct { unsigned __attr; }   => 4 bytes
//   pthread_condattr_t  = struct { unsigned __attr; }   => 4 bytes
//   Bionic LP64: both are `long` (8 bytes).  Forwarding init/settype/setclock
//   would write 4 bytes past the caller's object, and forwarding
//   pthread_{mutex,cond}_init would read 4 bytes past it.  Bionic's encodings
//   use only low bits (type/pshared/protocol, pshared/clock), so mc_pthread.c
//   round-trips through a local long and stores the low 32 bits.
// ---------------------------------------------------------------------------
#define MC_MUSL_ATTR32_SIZE 4

// ---------------------------------------------------------------------------
// Build-time proofs
// ---------------------------------------------------------------------------
// (a) our musl mirrors really have the musl sizes
_Static_assert(sizeof(struct mc_musl_sigset) == 128, "musl sigset_t is 128 B");
_Static_assert(sizeof(struct mc_musl_sigaction) == 152, "musl struct sigaction is 152 B on aarch64");
_Static_assert(offsetof(struct mc_musl_sigaction, sa_mask) == 8, "musl sigaction.sa_mask@8");
_Static_assert(offsetof(struct mc_musl_sigaction, sa_flags) == 136, "musl sigaction.sa_flags@136");
_Static_assert(offsetof(struct mc_musl_sigaction, sa_restorer) == 144, "musl sigaction.sa_restorer@144");
_Static_assert(sizeof(struct mc_musl_statvfs) == 112, "musl struct statvfs is 112 B on aarch64");
_Static_assert(offsetof(struct mc_musl_statvfs, f_flag) == 72, "musl statvfs.f_flag@72");
_Static_assert(offsetof(struct mc_musl_statvfs, f_type) == 88, "musl statvfs.f_type@88");
_Static_assert(sizeof(struct mc_musl_msghdr) == 56, "musl msghdr is 56 B on aarch64");
_Static_assert(offsetof(struct mc_musl_msghdr, msg_iovlen) == 24, "musl msghdr.msg_iovlen@24");
_Static_assert(offsetof(struct mc_musl_msghdr, msg_control) == 32, "musl msghdr.msg_control@32");
_Static_assert(offsetof(struct mc_musl_msghdr, msg_controllen) == 40, "musl msghdr.msg_controllen@40");
_Static_assert(offsetof(struct mc_musl_msghdr, msg_flags) == 48, "musl msghdr.msg_flags@48");
_Static_assert(sizeof(struct mc_musl_cmsghdr) == 16, "musl cmsghdr is 16 B on aarch64");

// (b) the Bionic side of every translated object is what we think it is
_Static_assert(sizeof(sigset64_t) == 8, "Bionic LP64 sigset64_t is 8 B");
_Static_assert(sizeof(struct sigaction64) == 32, "Bionic LP64 sigaction64 is 32 B");
_Static_assert(sizeof(struct msghdr) == 56, "Bionic LP64 msghdr is 56 B");
_Static_assert(offsetof(struct msghdr, msg_iovlen) == 24, "Bionic msghdr.msg_iovlen@24 (size_t)");
_Static_assert(offsetof(struct msghdr, msg_controllen) == 40, "Bionic msghdr.msg_controllen@40 (size_t)");
_Static_assert(offsetof(struct msghdr, msg_flags) == 48, "Bionic msghdr.msg_flags@48");
_Static_assert(sizeof(pthread_mutexattr_t) == 8, "Bionic LP64 pthread_mutexattr_t is long (8 B)");
_Static_assert(sizeof(pthread_condattr_t) == 8, "Bionic LP64 pthread_condattr_t is long (8 B)");

// (c) objects FORWARDED untranslated because both libcs use the same layout.
//     musl aarch64 struct stat (arch/aarch64/bits/stat.h) is the kernel layout:
//     st_dev@0 st_ino@8 st_mode@16 st_nlink@20 st_uid@24 st_gid@28 st_rdev@32
//     __pad@40 st_size@48 st_blksize@56 __pad2@60 st_blocks@64 st_atim@72
//     st_mtim@88 st_ctim@104 __unused@120 => 128
_Static_assert(sizeof(struct stat) == 128, "Bionic arm64 struct stat is the 128 B kernel stat");
_Static_assert(offsetof(struct stat, st_ino) == 8, "stat.st_ino@8");
_Static_assert(offsetof(struct stat, st_mode) == 16, "stat.st_mode@16");
_Static_assert(offsetof(struct stat, st_nlink) == 20, "stat.st_nlink@20");
_Static_assert(offsetof(struct stat, st_rdev) == 32, "stat.st_rdev@32");
_Static_assert(offsetof(struct stat, st_size) == 48, "stat.st_size@48");
_Static_assert(offsetof(struct stat, st_blksize) == 56, "stat.st_blksize@56");
_Static_assert(offsetof(struct stat, st_blocks) == 64, "stat.st_blocks@64");
_Static_assert(offsetof(struct stat, st_atim) == 72, "stat.st_atim@72");
_Static_assert(offsetof(struct stat, st_mtim) == 88, "stat.st_mtim@88");
_Static_assert(offsetof(struct stat, st_ctim) == 104, "stat.st_ctim@104");
//     musl generic struct statfs (arch/generic/bits/statfs.h) == kernel statfs
_Static_assert(sizeof(struct statfs) == 120, "Bionic arm64 statfs is the 120 B kernel statfs");
_Static_assert(offsetof(struct statfs, f_blocks) == 16, "statfs.f_blocks@16");
_Static_assert(offsetof(struct statfs, f_fsid) == 56, "statfs.f_fsid@56");
_Static_assert(offsetof(struct statfs, f_namelen) == 64, "statfs.f_namelen@64");
_Static_assert(offsetof(struct statfs, f_frsize) == 72, "statfs.f_frsize@72");
_Static_assert(offsetof(struct statfs, f_flags) == 80, "statfs.f_flags@80");
//     time: time_t and long are both 64 bit, so timespec/timeval agree.
_Static_assert(sizeof(time_t) == 8 && sizeof(off_t) == 8, "LP64: time_t and off_t are 64 bit");
_Static_assert(sizeof(struct timespec) == 16, "timespec is 16 B on both libcs");
_Static_assert(sizeof(struct timeval) == 16, "timeval is 16 B on both libcs");
//     struct tm: nine ints, then long tm_gmtoff, then const char *tm_zone
_Static_assert(sizeof(struct tm) == 56 && offsetof(struct tm, tm_gmtoff) == 40 &&
               offsetof(struct tm, tm_zone) == 48, "struct tm layout agrees with musl");
//     rusage: musl is 272 B (two timevals, 14 longs, 16 reserved longs); Bionic
//     writes the 144 B kernel prefix, which is the identical leading part.
_Static_assert(sizeof(struct rusage) == 144 && offsetof(struct rusage, ru_maxrss) == 32,
               "Bionic rusage is the 144 B kernel prefix of musl's 272 B struct");
_Static_assert(sizeof(struct rlimit) == 16, "rlimit is two 64-bit words on both libcs");
_Static_assert(sizeof(struct utsname) == 6 * 65, "utsname is 6 x 65 bytes on both libcs");
_Static_assert(sizeof(struct pollfd) == 8, "pollfd is 8 B on both libcs");
_Static_assert(sizeof(struct dirent) == 280 && offsetof(struct dirent, d_name) == 19,
               "dirent is the kernel dirent64 on both libcs");
_Static_assert(sizeof(struct mallinfo) == 10 * sizeof(size_t),
               "mallinfo is ten size_t on both libcs (musl __MALLINFO_BODY)");
_Static_assert(sizeof(struct lconv) == 96 && offsetof(struct lconv, int_n_sign_posn) == 93,
               "struct lconv has the same POSIX field order on both libcs");
_Static_assert(sizeof(struct dl_phdr_info) == 64, "dl_phdr_info agrees with musl <link.h>");
_Static_assert(sizeof(mbstate_t) == 8, "mbstate_t is 8 B on both libcs");

// (d) "musl allocates at least as much as Bionic uses": objects the musl side
//     allocates and only Bionic functions ever touch.
_Static_assert(40 >= sizeof(pthread_mutex_t),  "musl pthread_mutex_t (40 B) covers Bionic's");
_Static_assert(48 >= sizeof(pthread_cond_t),   "musl pthread_cond_t (48 B) covers Bionic's");
_Static_assert(56 >= sizeof(pthread_rwlock_t), "musl pthread_rwlock_t (56 B) covers Bionic's");
_Static_assert(56 >= sizeof(pthread_attr_t),   "musl pthread_attr_t (56 B) covers Bionic's");
_Static_assert(32 >= sizeof(sem_t),            "musl sem_t (32 B) covers Bionic's");
_Static_assert(4  >= sizeof(pthread_key_t),    "musl pthread_key_t (4 B) covers Bionic's");
_Static_assert(4  >= sizeof(pthread_once_t),   "musl pthread_once_t (4 B) covers Bionic's");
_Static_assert(8  >= sizeof(pthread_t),        "musl pthread_t (8 B) covers Bionic's");
_Static_assert(128 >= sizeof(cpu_set_t),       "musl cpu_set_t (128 B) covers Bionic's");
_Static_assert(24 >= sizeof(stack_t),          "musl stack_t (24 B) covers Bionic's");

// (e) ...and the two members of that family where the inequality goes the
//     WRONG way on LP64.  These are the tripwires behind mc_pthread.c.
_Static_assert(MC_MUSL_ATTR32_SIZE < sizeof(pthread_mutexattr_t),
               "Bionic pthread_mutexattr_t no longer exceeds musl's -- mc_pthread.c can forward");
_Static_assert(MC_MUSL_ATTR32_SIZE < sizeof(pthread_condattr_t),
               "Bionic pthread_condattr_t no longer exceeds musl's -- mc_pthread.c can forward");

#endif // MC_MUSL_ABI_H
