// ============================================================================
// mc_pthread.c -- pthread entry points that cannot be forwarded (arm64).
// Design: doc/design/compat/aosp_egl_compat_oh_gpu_design_v3.html ch8
//
// On LP64 the large pthread objects agree or are larger on the musl side
// (mutex 40/40, cond 48/48, rwlock 56/56, attr 56/56, sem 32/16), pinned by
// _Static_assert in mc_musl_abi.h, so they are forwarded.  (The arm32
// pthread_rwlock_t handle cell is gone: musl's object is no longer smaller.)
//
// The inequality goes the WRONG way for the two attribute objects:
//
//   musl   pthread_mutexattr_t / pthread_condattr_t = struct { unsigned }  4 B
//   Bionic pthread_mutexattr_t / pthread_condattr_t = long                 8 B
//
// Forwarding pthread_mutexattr_init/settype/destroy or pthread_condattr_init/
// setclock/destroy would WRITE 4 bytes past a caller-owned object, and
// forwarding pthread_mutex_init/pthread_cond_init would READ 4 bytes past it.
// Bionic's encodings live in the low bits (mutexattr: type | pshared |
// protocol; condattr: pshared | clock -- bionic pthread_mutex.cpp /
// pthread_cond.cpp), so every call below goes through a local long and keeps
// the low 32 bits in the musl object.  The one Bionic value with high bits is
// the "destroyed" marker (-1) written by the destroy calls; storing its low
// half keeps the object destroyed (0xffffffff is not a valid encoding either).
//
// The attribute constants the caller passes (PTHREAD_MUTEX_NORMAL/RECURSIVE/
// ERRORCHECK = 0/1/2, PTHREAD_PROCESS_*, CLOCK_*) have the same values in both
// libcs (POSIX/kernel numbering).
// ============================================================================
#include "mc_musl_abi.h"

static inline long mc_attr_load(const void *musl_attr)
{
    return (long)(unsigned long)*(const unsigned *)musl_attr;
}

// Store Bionic's encoding into the 4-byte musl object.  A non-destroy result
// with high bits set would mean Bionic changed its encoding; refuse it loudly
// (EINVAL) instead of silently dropping bits.
static inline int mc_attr_store(void *musl_attr, long b, int allow_high)
{
    if (!allow_high && ((unsigned long)b >> 32) != 0) return EINVAL;
    *(unsigned *)musl_attr = (unsigned)(unsigned long)b;
    return 0;
}

// ---------------------------------------------------------------------------
// mutex attributes
// ---------------------------------------------------------------------------
__attribute__((visibility("default")))
int pthread_mutexattr_init(pthread_mutexattr_t *a)
{
    long b;
    int r = MC_CALL(pthread_mutexattr_init, int (*)(long *))(&b);
    return r != 0 ? r : mc_attr_store(a, b, 0);
}

__attribute__((visibility("default")))
int pthread_mutexattr_settype(pthread_mutexattr_t *a, int type)
{
    long b = mc_attr_load(a);
    int r = MC_CALL(pthread_mutexattr_settype, int (*)(long *, int))(&b, type);
    return r != 0 ? r : mc_attr_store(a, b, 0);
}

__attribute__((visibility("default")))
int pthread_mutexattr_destroy(pthread_mutexattr_t *a)
{
    long b = mc_attr_load(a);
    int r = MC_CALL(pthread_mutexattr_destroy, int (*)(long *))(&b);
    return r != 0 ? r : mc_attr_store(a, b, 1);
}

__attribute__((visibility("default")))
int pthread_mutex_init(pthread_mutex_t *m, const pthread_mutexattr_t *a)
{
    long b;
    if (a) b = mc_attr_load(a);
    return MC_CALL(pthread_mutex_init, int (*)(pthread_mutex_t *, const long *))
               (m, a ? &b : NULL);
}

// ---------------------------------------------------------------------------
// condition-variable attributes
// ---------------------------------------------------------------------------
__attribute__((visibility("default")))
int pthread_condattr_init(pthread_condattr_t *a)
{
    long b;
    int r = MC_CALL(pthread_condattr_init, int (*)(long *))(&b);
    return r != 0 ? r : mc_attr_store(a, b, 0);
}

__attribute__((visibility("default")))
int pthread_condattr_setclock(pthread_condattr_t *a, clockid_t clock)
{
    long b = mc_attr_load(a);
    int r = MC_CALL(pthread_condattr_setclock, int (*)(long *, clockid_t))(&b, clock);
    return r != 0 ? r : mc_attr_store(a, b, 0);
}

__attribute__((visibility("default")))
int pthread_condattr_destroy(pthread_condattr_t *a)
{
    long b = mc_attr_load(a);
    int r = MC_CALL(pthread_condattr_destroy, int (*)(long *))(&b);
    return r != 0 ? r : mc_attr_store(a, b, 1);
}

__attribute__((visibility("default")))
int pthread_cond_init(pthread_cond_t *c, const pthread_condattr_t *a)
{
    long b;
    if (a) b = mc_attr_load(a);
    return MC_CALL(pthread_cond_init, int (*)(pthread_cond_t *, const long *))
               (c, a ? &b : NULL);
}
