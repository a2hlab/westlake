// ============================================================================
// mc_stat.c -- filesystem statistics (arm64).
// Design: doc/design/compat/aosp_egl_compat_oh_gpu_design_v3.html ch8
//
// On arm64 stat/fstat/lstat/fstatat and statfs/fstatfs are FORWARDED: musl's
// aarch64 struct stat and generic struct statfs are the kernel layouts, and so
// are Bionic's (offset proofs in mc_musl_abi.h, section (c)).
//
// statvfs is the one translation left.  musl's LP64 struct is 112 bytes with
// f_type at offset 88; Bionic's LP64 struct is also 112 bytes but keeps
// reserved words there, so Bionic's statvfs would hand back f_type == 0.  musl
// builds statvfs from statfs (src/stat/statvfs.c); this is a transcription of
// its fixup(), including the f_frsize fallback and f_favail = f_ffree.
// ============================================================================
#include "mc_musl_abi.h"

static void mc_statvfs_fixup(struct mc_musl_statvfs *out, const struct statfs *in)
{
    mc_bzero(out, sizeof(*out));

    out->f_bsize   = in->f_bsize;
    out->f_frsize  = in->f_frsize ? in->f_frsize : in->f_bsize;
    out->f_blocks  = in->f_blocks;
    out->f_bfree   = in->f_bfree;
    out->f_bavail  = in->f_bavail;
    out->f_files   = in->f_files;
    out->f_ffree   = in->f_ffree;
    out->f_favail  = in->f_ffree;
    out->f_fsid    = (unsigned long)(unsigned)in->f_fsid.__val[0];
    out->f_flag    = in->f_flags;
    out->f_namemax = in->f_namelen;
    out->f_type    = (unsigned int)in->f_type;
}

__attribute__((visibility("default")))
int statvfs(const char *path, struct statvfs *buf)
{
    struct statfs kbuf;
    int r = MC_CALL(statfs, int (*)(const char *, struct statfs *))(path, &kbuf);
    if (r != 0) return r;
    mc_statvfs_fixup((struct mc_musl_statvfs *)buf, &kbuf);
    return 0;
}
