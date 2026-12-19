// ============================================================================
// mc_signal.c -- the musl signal-surface entry points that cannot be forwarded.
// Design: doc/design/compat/aosp_egl_compat_oh_gpu_design_v3.html ch8
//
// musl's sigset_t is 128 bytes; Bionic's LP64 sigset_t (== sigset64_t) is 8.
// Everything here exists because of that gap:
//
//   * sigemptyset / sigfillset must NOT be forwarded.  Bionic would write 8
//     bytes and leave the other 120 bytes of the caller's object holding
//     whatever was there; the next mask call would carry garbage.  They are
//     handled here, on the full musl object.
//   * pthread_sigmask / sigaction translate the set in both directions, and
//     sigaction also repacks fields whose ORDER differs between the libcs.
//
// Entry points that only READ a set through the kernel (sigaddset/sigdelset/
// sigismember/ppoll/...) are forwarded: Bionic touches exactly the first 8
// bytes, which is where all 64 Linux signals live in both layouts.
//
// The definitions use Bionic's prototypes (that is what <signal.h> declares)
// and cast to the musl mirror inside.
// ============================================================================
#include "mc_musl_abi.h"

#ifndef SA_RESTORER
#define SA_RESTORER 0x04000000
#endif

// ---------------------------------------------------------------------------
// set construction
//
// Built on Bionic's *64 builders rather than by writing bit patterns: the
// "fill" mask is "everything except the C library's own reserved signals",
// and in this process the C library is Bionic.
// ---------------------------------------------------------------------------
__attribute__((visibility("default")))
int sigemptyset(sigset_t *set)
{
    sigset64_t b;
    int r = MC_CALL(sigemptyset64, int (*)(sigset64_t *))(&b);
    if (r == 0) mc_sigset_b2m(&b, (struct mc_musl_sigset *)set);
    return r;
}

__attribute__((visibility("default")))
int sigfillset(sigset_t *set)
{
    sigset64_t b;
    int r = MC_CALL(sigfillset64, int (*)(sigset64_t *))(&b);
    if (r == 0) mc_sigset_b2m(&b, (struct mc_musl_sigset *)set);
    return r;
}

// ---------------------------------------------------------------------------
// mask manipulation
// ---------------------------------------------------------------------------
__attribute__((visibility("default")))
int pthread_sigmask(int how, const sigset_t *set, sigset_t *old)
{
    sigset64_t bset, bold;
    if (set) mc_sigset_m2b((const struct mc_musl_sigset *)set, &bset);
    // pthread_sigmask reports failure as a positive errno, not -1/errno.
    int r = MC_CALL(pthread_sigmask64, int (*)(int, const sigset64_t *, sigset64_t *))
                (how, set ? &bset : NULL, old ? &bold : NULL);
    if (r == 0 && old) mc_sigset_b2m(&bold, (struct mc_musl_sigset *)old);
    return r;
}

// ---------------------------------------------------------------------------
// disposition
//
//   musl   : handler@0 mask@8(128) flags@136 restorer@144      [152 bytes]
//   Bionic : flags@0   handler@8   mask@16(8) restorer@24       [32 bytes]
// so this is a per-field repack, never a copy.
//
// SA_RESTORER: musl's own sigaction always replaces the caller's restorer with
// musl's trampoline (src/signal/sigaction.c).  In this process the trampoline
// that matches the running libc is Bionic's, so the flag and pointer are
// stripped on the way in and sigaction64 installs its own.  On the way out
// handler/flags/mask are copied and the caller's sa_restorer is left as it
// was -- exactly what musl does.
// ---------------------------------------------------------------------------
__attribute__((visibility("default")))
int sigaction(int sig, const struct sigaction *act, struct sigaction *old)
{
    const struct mc_musl_sigaction *m = (const struct mc_musl_sigaction *)act;
    struct mc_musl_sigaction *mo = (struct mc_musl_sigaction *)old;
    struct sigaction64 b, bo;

    mc_bzero(&b, sizeof(b));
    mc_bzero(&bo, sizeof(bo));
    if (m) {
        b.sa_handler = (void (*)(int))m->sa_handler_;
        b.sa_flags = m->sa_flags & ~SA_RESTORER;
        b.sa_restorer = NULL;
        mc_sigset_m2b(&m->sa_mask, &b.sa_mask);
    }

    int r = MC_CALL(sigaction64, int (*)(int, const struct sigaction64 *, struct sigaction64 *))
                (sig, m ? &b : NULL, mo ? &bo : NULL);

    if (r == 0 && mo) {
        mo->sa_handler_ = (void *)bo.sa_handler;
        mo->sa_flags = bo.sa_flags;
        mc_sigset_b2m(&bo.sa_mask, &mo->sa_mask);
    }
    return r;
}
